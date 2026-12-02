"""How well do the tags of a run agree with a catalogue a person filled in?

The catalogue is `manually_validated_wwf_data_catalog.csv`: 511 pages of the Faculty of Business,
Economics and Informatics, each with a scope, a study level, an expert domain, a topic and a format.
The run is `runs/wwf-validation`: the same URLs, scraped and tagged by the semanticer, with its
inferred taxonomy left uncorrected. This script joins the two by URL, gives each compared field a
verdict (exact, partial, wrong) and a note out of 100.

    .venv/bin/python benchmarks/catalogue_validation.py              # the deterministic fields
    .venv/bin/python benchmarks/catalogue_validation.py --subject    # also judge the subject (calls Claude)
    .venv/bin/python benchmarks/catalogue_validation.py --dest browser/validation   # write the Validation tab's data

The sets of terms below (WWF, CENTRAL, TOPIC, ...) name nodes of that run's inferred taxonomy. They were
written by hand after reading its tree: a new semanticer pass gives other ids, and the sets must be
read again. `docs/validation.md` explains the method and its limits.
"""
import asyncio
import collections
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "wwf-validation"
MANUAL = ROOT / "manually_validated_wwf_data_catalog.csv"
WEIGHTS = {"organisation": 30, "theme": 30, "level": 15, "subject": 20, "format": 5}
VALUE = {"exact": 1.0, "partial": 0.5, "wrong": 0.0}


def norm(url):
    s = urlsplit(url.strip())
    host = (s.hostname or "").removeprefix("www.")
    path = unicodedata.normalize("NFC", unquote(s.path)).rstrip("/")
    if path.endswith(".html"):
        path = path[:-5]
    query = "&".join(sorted(f"{k}={v}" for k, v in parse_qsl(s.query)))
    return host + path.lower() + ("?" + query if query else "")


taxo = json.loads((RUN / "infered_taxonomy.json").read_text())
PARENT, AXIS, LABEL = {}, {}, {}
for axis in taxo["axes"]:
    for n in axis["nodes"]:
        PARENT[n["id"]] = n["parent"]
        AXIS[n["id"]] = axis["id"]
        LABEL[n["id"]] = n["labels"].get("fr") or next(iter(n["labels"].values()))


def up(node):
    """The node and everything above it."""
    while node:
        yield node
        node = PARENT.get(node)


def under(doc_nodes, roots):
    """True when a node of the document is one of `roots` or below one."""
    return any(a in roots for n in doc_nodes for a in up(n))


def S(text):
    ids = set(text.split())
    unknown = ids - set(PARENT)
    assert not unknown, unknown
    return ids


# --- scope -> organisation -------------------------------------------------
WWF = S("faculte_des_sciences_economiques decanat decanat_des_etudes study_coordination")
DEPT = {"DBA": S("institut_fur_betriebswirtschaftslehre"), "IFI": S("institut_fur_informatik"),
        "DF": S("department_of_finance"), "ECON": S("institut_fur_volkswirtschaftslehre")}
CENTRAL = S("services_centraux universite_de_zurich direction_de_l_universite conseil_de_l_universite "
            "commission_de_recours commission ecoles_doctorales_et_centres campus_et_sites")


def organisation(scope, nodes):
    org = [n for n in nodes if AXIS[n] == "organisation"]
    if scope == "UZH":
        if under(org, CENTRAL):
            return "exact"
        return "wrong" if under(org, WWF) or not org else "partial"
    if scope == "OEC":
        return "exact" if under(org, WWF) else "wrong"
    if under(org, DEPT[scope]):
        return "exact"
    return "partial" if under(org, WWF) else "wrong"


# --- BA/MA -> offre_etudes -------------------------------------------------
def level(value, nodes):
    ba, ma = "bachelor" in nodes, "master" in nodes
    if value == "Both":
        return "exact" if ba == ma else "partial"
    mine, other = (ba, ma) if value == "BA" else (ma, ba)
    if mine and not other:
        return "exact"
    return "partial" if mine else "wrong"


# --- expert/topic -> concepts ----------------------------------------------
EXCHANGE = S("mobilite_et_echanges echange_et_mobilite relations_internationales etudiants_en_echange "
             "bourse_de_mobilite bourse_semp mobility_online candidature_mobility_online semestre_de_mobilite movetia")
STUDIES = S("etudes_et_enseignement")
HEALTH = S("sante_et_bien_etre conseil_et_soutien handicap_et_accessibilite conseil_psychologique "
           "service_etudes_et_handicap counselling_coaching_eth etudiants_avec_handicap famille_et_conciliation "
           "assurance_maladie discrimination_et_harcelement")
INFRA = S("campus_et_batiments logement bibliotheques restauration transport recherche_documentaire "
          "bibliotheque_universitaire service_du_logement bibliotheques_et_archives campus_et_sites")
CAREER = S("carriere career_services")
TOPIC = {  # (expert, topic) -> (exact, partial)
    ("Associations", "Associations"): (S("associations_et_engagement associations"), set()),
    ("Career", "Career"): (CAREER, set()),
    ("Career", "Job"): (S("emploi_et_stages offre_d_emploi"), CAREER | S("alumni_organisation")),
    ("Career", "Mentoring"): (S("mentorat"), CAREER | S("conseil_et_soutien")),
    ("Events", "Events"): (S("evenements actualites_et_evenements"), set()),
    ("Exchange", "Exchange"): (EXCHANGE, set()),
    ("Exchange", "Exchange Incoming"): (S("etudiants_internationaux visa_et_sejour installation_a_zurich accueil_etudiants "
                                          "uzh_for_international_students_and_scholars uzh_international_summer_schools "
                                          "etudiants_en_echange etudiants_entrants candidats_internationaux ecole_d_ete "
                                          "migration_office_zurich"), EXCHANGE),
    ("Exchange", "Exchange Outgoing"): (S("mobilite_sortante sejour_d_etudes_a_l_etranger stages_a_l_etranger universites_partenaires "
                                          "accords_d_echange accords_universitaires accords_par_discipline outgoing_team "
                                          "candidature_a_un_echange mobilite_suisse"), EXCHANGE),
    ("Fun", "Fun"): (S("sport culture_et_loisirs vie_etudiante asvz restauration"), set()),
    ("General Info", "General Info"): (S("page_d_accueil portraits_et_listes accueil direction_et_organes_themes communication"),
                                       S("pages_d_information organisation_et_gouvernance")),
    ("General Info", "Apps"): (S("application_mobile"), S("outils_numeriques")),
    ("General Info", "IT"): (S("outils_numeriques informatique_centrale"), set()),
    ("General Info", "Navigation"): (S("campus_et_batiments campus_et_sites transport"), set()),
    ("Health", "Health"): (HEALTH, set()),
    ("Health", "Mental Health"): (S("sante_mentale conseil_psychologique_themes consultation_psychologique gestion_du_stress "
                                    "anxiete_liee_aux_examens conseil_psychologique counselling_coaching_eth"), HEALTH),
    ("IT", "IT"): (S("outils_numeriques informatique_centrale"), set()),
    ("Infrastructure", "Food"): (S("restauration"), INFRA),
    ("Infrastructure", "Infrastructure"): (INFRA, set()),
    ("Infrastructure", "Libraries"): (S("bibliotheques bibliotheque_universitaire bibliotheques_et_archives"), INFRA),
    ("Research", "Research"): (S("recherche seminaire these article"), set()),
    ("Studies", "Assessment"): (S("niveau_d_evaluation"), STUDIES),
    ("Studies", "Courses"): (S("modules_et_cours seminaire inscription_aux_seminaires cours_de_langues liste_de_lecture"), STUDIES),
    ("Studies", "Events"): (S("evenements actualites_et_evenements accueil"), STUDIES),
    ("Studies", "Exams"): (S("examens_et_evaluation safe_exam_browser releve_de_notes"), STUDIES),
    ("Studies", "Exchange Outgoing"): (S("mobilite_sortante sejour_d_etudes_a_l_etranger stages_a_l_etranger universites_partenaires "
                                         "accords_d_echange accords_universitaires accords_par_discipline outgoing_team "
                                         "candidature_a_un_echange mobilite_suisse"), EXCHANGE),
    ("Studies", "General Info"): (S("inscription_et_immatriculation planification_et_calendrier conseil_et_soutien "
                                    "frais_et_financement_des_etudes exmatriculation_et_conge attestations_et_documents "
                                    "diplome_et_fin_des_etudes service_militaire_et_civil conseil_aux_etudes "
                                    "service_de_financement_des_etudes chancellerie_des_etudiants"), STUDIES),
    ("Studies", "Regulations"): (S("regles_et_documents_officiels reglement_d_etudes rahmenverordnung recours_et_oppositions "
                                   "droit_et_protection_des_donnees"), STUDIES),
    ("Studies", "Studies"): (STUDIES, set()),
    ("Studies", "Study Programs"): (S("structure_des_programmes admission choix_et_changement_d_etudes programmes_et_enseignement"), STUDIES),
    ("Studies", "Theses"): (S("travaux_de_fin_d_etudes these"), STUDIES),
    ("Teaching Diploma", "Teaching Diploma"): (S("diplome_d_enseignement formation_des_enseignants"), S("enseignement education")),
}


def theme(expert, topic, nodes):
    exact, partial = TOPIC[(expert, "General Info" if topic == "General info" else topic)]
    if under(nodes, exact):
        return "exact"
    return "partial" if under(nodes, partial) else "wrong"


# --- source_type -> format -------------------------------------------------
FORMAT = {"webpage": "text/html", "pdf": "application/pdf",
          "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def fmt(source_type, content_type):
    return "exact" if (content_type or "").split(";")[0].strip() == FORMAT[source_type.lower()] else "wrong"


# --- join ------------------------------------------------------------------
def load():
    crawl = json.loads((RUN / "crawl.json").read_text())["pages"]
    pages = crawl.values() if isinstance(crawl, dict) else crawl
    by_url = {}
    for p in pages:
        for u in {p["url"], p.get("normalized_url") or p["url"]}:
            by_url.setdefault(norm(u), p)
    docs = {norm(d["url"]): d for d in taxo["documents"]}
    rows = []
    for r in csv.DictReader(MANUAL.open(encoding="utf-8")):
        key = norm(r["url"])
        host = urlsplit(r["url"].strip()).hostname or ""
        page = by_url.get(key)
        if not (host == "uzh.ch" or host.endswith(".uzh.ch")):
            status = "external"
        elif page is None:
            status = "absent"
        elif page["status"] == "failed":
            status = "not_found" if "404" in str(page.get("error")) else "robots" if "robots" in str(page.get("error")) else "failed"
        else:
            status = page["status"]
        rows.append({"row": r, "page": page, "doc": docs.get(key), "status": status})
    return rows


SYSTEM = """You compare two descriptions of one web document of the University of Zurich.
A: a name and a description written by a person (English or German).
B: a title and the start of a summary written by a model (French).
For each numbered pair answer whether A and B describe the same document content:
"exact" (same subject), "partial" (related, but one misses or shifts the main subject), "wrong" (different subjects).
Judge the subject only, not the language or the level of detail.
Answer with one JSON object and nothing else: {"1": "exact", "2": "partial", ...}"""


def summary_start(page):
    text = (RUN / page["summary_path"]).read_text()
    text = re.sub(r"^---.*?---\s*", "", text, flags=re.S)
    return re.sub(r"\s+", " ", text)[:700]


async def judge_subject(rows):
    sys.path.insert(0, str(ROOT / "src"))
    from uzh_crawler.config import SEMANTIC_MODEL
    from uzh_crawler.llm.claude_cli import ClaudeCliChat
    cache_file = RUN / "subject_verdicts.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    todo = [x for x in rows if x["doc"] and x["row"]["id"] not in cache]
    chat = ClaudeCliChat(effort="low")
    await chat.prepare()
    gate = asyncio.Semaphore(8)

    async def one(batch):
        user = "\n\n".join(
            f"{i}.\nA: {x['row']['name']} — {x['row']['data_source']} — {x['row']['description'][:500]}\n"
            f"B: {x['page'].get('title')} — {summary_start(x['page'])}" for i, x in enumerate(batch, 1))
        async with gate:
            for _ in range(2):
                try:
                    out = await chat.text(model=SEMANTIC_MODEL, system=SYSTEM, user=user)
                    got = json.loads(out[out.index("{"):out.rindex("}") + 1])
                    if all(got.get(str(i)) in VALUE for i in range(1, len(batch) + 1)):
                        for i, x in enumerate(batch, 1):
                            cache[x["row"]["id"]] = got[str(i)]
                        return
                except Exception as error:  # noqa: BLE001
                    print("subject batch failed:", error, file=sys.stderr)
    await asyncio.gather(*(one(todo[i:i + 10]) for i in range(0, len(todo), 10)))
    cache_file.write_text(json.dumps(cache, indent=1))
    return cache


def main():
    rows = load()
    subject = asyncio.run(judge_subject(rows)) if "--subject" in sys.argv else (
        json.loads((RUN / "subject_verdicts.json").read_text()) if (RUN / "subject_verdicts.json").exists() else {})
    print("situation:", dict(collections.Counter(x["status"] for x in rows)))
    out, tally = [], collections.defaultdict(collections.Counter)
    for x in rows:
        r, line = x["row"], {k: x["row"][k] for k in ("id", "scope", "BA/MA", "expert", "topic", "source_type", "name", "url")}
        line["run_status"] = x["status"]
        if x["doc"]:
            nodes = x["doc"]["nodes"]
            v = {"organisation": organisation(r["scope"], nodes), "level": level(r["BA/MA"], nodes),
                 "theme": theme(r["expert"], r["topic"], nodes),
                 "format": fmt(r["source_type"], x["page"].get("content_type")), "subject": subject.get(r["id"], "")}
            for axis in ("organisation", "offre_etudes", "themes", "types_document", "publics"):
                line["found_" + axis] = " | ".join(LABEL[n] for n in nodes if AXIS[n] == axis)
            line["found_title"] = x["doc"]["title"]
            line.update({"verdict_" + k: val for k, val in v.items()})
            for k, val in v.items():
                if val:
                    tally[k][val] += 1
            tally["level_BA_MA" if r["BA/MA"] != "Both" else "level_Both"][v["level"]] += 1
            tally["theme_without_General_Info" if "general info" not in r["topic"].lower() else "theme_General_Info"][v["theme"]] += 1
            tally["org:" + r["scope"]][v["organisation"]] += 1
            tally["topic:" + r["expert"] + "/" + ("General Info" if r["topic"] == "General info" else r["topic"])][v["theme"]] += 1
        out.append(line)
    fields = list(dict.fromkeys(k for line in out for k in line))
    with (RUN / "validation_details.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out)

    def rate(c):
        n = sum(c.values())
        return sum(VALUE[k] * v for k, v in c.items()) / n if n else None

    report = {}
    for k in sorted(tally):
        c = tally[k]
        report[k] = {"n": sum(c.values()), "exact": c["exact"], "partial": c["partial"], "wrong": c["wrong"], "score": round(100 * rate(c), 1)}
        print(f"{k:55s} n={report[k]['n']:4d} exact={c['exact']:4d} partial={c['partial']:4d} wrong={c['wrong']:4d} -> {report[k]['score']}")
    parts = {"organisation": rate(tally["organisation"]), "theme": rate(tally["theme"]), "level": rate(tally["level_BA_MA"]),
             "subject": rate(tally["subject"]), "format": rate(tally["format"])}
    have = {k: v for k, v in parts.items() if v is not None}
    total = sum(WEIGHTS[k] * v for k, v in have.items()) / sum(WEIGHTS[k] for k in have) * 100
    print("parts:", {k: round(100 * v, 1) for k, v in have.items()}, "-> note", round(total, 1))
    no_gi = dict(have, theme=rate(tally["theme_without_General_Info"]))
    print("note without General Info:", round(sum(WEIGHTS[k] * v for k, v in no_gi.items()) / sum(WEIGHTS[k] for k in no_gi) * 100, 1))
    (RUN / "validation_report.json").write_text(json.dumps({"fields": report, "note": round(total, 1)}, indent=1, ensure_ascii=False))
    if "--dest" in sys.argv:
        export(Path(sys.argv[sys.argv.index("--dest") + 1]), rows, out, report, have, rate, tally)


def labels(ids):
    return sorted(LABEL[i] for i in ids)


def export(dest, rows, lines, report, parts, rate, tally):
    """Write validation.json, the data of the dashboard's Validation tab. No contact person, no description."""
    def note(p):
        return round(sum(WEIGHTS[k] * v for k, v in p.items()) / sum(WEIGHTS[k] for k in p) * 100, 1)

    counts = collections.Counter(r["scope"] for r in (x["row"] for x in rows))
    topics = collections.Counter((x["row"]["expert"], "General Info" if x["row"]["topic"] == "General info" else x["row"]["topic"]) for x in rows)
    short = {"exact": "e", "partial": "p", "wrong": "w", "": ""}
    data_rows = []
    for x, line in zip(rows, lines):
        r = x["row"]
        item = {"id": int(r["id"]), "scope": r["scope"], "level": r["BA/MA"], "expert": r["expert"],
                "topic": "General Info" if r["topic"] == "General info" else r["topic"],
                "type": r["source_type"].lower(), "name": r["name"], "source": r["data_source"], "url": r["url"].strip(), "status": x["status"]}
        if x["page"] is not None and x["page"].get("error"):
            item["error"] = str(x["page"]["error"])[:120]
        if x["doc"]:
            item["title"] = x["doc"]["title"]
            for key, axis in (("org", "organisation"), ("themes", "themes"), ("levels", "offre_etudes"), ("types", "types_document"), ("publics", "publics")):
                item[key] = [LABEL[n] for n in x["doc"]["nodes"] if AXIS[n] == axis]
            item["format"] = (x["page"].get("content_type") or "").split(";")[0]
            item["v"] = {k[0]: short[line["verdict_" + k]] for k in ("organisation", "theme", "level", "subject", "format")}
        data_rows.append(item)
    tagged = [x for x in rows if x["doc"]]
    data = {
        "kind": "catalogue_validation", "run": RUN.name, "date": taxo.get("updated_at"), "model": taxo.get("model"),
        "catalogue": {"file": MANUAL.name, "rows": len(rows)},
        "documents": len({x["doc"]["url"] for x in tagged}), "scored": len(tagged),
        "weights": WEIGHTS, "note": note(parts),
        "note_without_general_info": note(dict(parts, theme=rate(tally["theme_without_General_Info"]))),
        "note_without_subject": note({k: v for k, v in parts.items() if k != "subject"}),
        "coverage": dict(collections.Counter(x["status"] for x in rows)),
        "fields": {k: report[k] for k in ("organisation", "theme", "level_BA_MA", "level_Both", "subject", "format", "theme_without_General_Info")},
        "by_scope": [dict(report["org:" + s], key=s) for s in ("UZH", "OEC", "DBA", "IFI", "DF", "ECON") if "org:" + s in report],
        "by_topic": [dict(report["topic:" + e + "/" + t], expert=e, topic=t) for (e, t) in sorted(TOPIC) if "topic:" + e + "/" + t in report],
        "terms_per_document": {axis: round(sum(sum(AXIS[n] == axis for n in x["doc"]["nodes"]) for x in tagged) / len(tagged), 1) for axis in ("organisation", "themes")},
        "mapping": {
            "scope": [{"scope": "UZH", "rows": counts["UZH"], "exact": labels(CENTRAL), "partial": [], "rule": "central"},
                      {"scope": "OEC", "rows": counts["OEC"], "exact": labels(WWF), "partial": []}]
                     + [{"scope": s, "rows": counts[s], "exact": labels(DEPT[s]), "partial": labels(WWF)} for s in ("DBA", "IFI", "DF", "ECON")],
            "topic": [{"expert": e, "topic": t, "rows": topics[(e, t)], "exact": labels(TOPIC[(e, t)][0]), "partial": labels(TOPIC[(e, t)][1])} for (e, t) in sorted(TOPIC)],
        },
        "rows": data_rows,
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "validation.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"validation: {len(data_rows)} rows, {data['scored']} scored, note {data['note']} -> {dest / 'validation.json'}")


if __name__ == "__main__":
    main()
