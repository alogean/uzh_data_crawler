"""The semanticer stage: a summary and free tags per document, then one taxonomy per run.

- ``prompt``: what the model is asked about one document.
- ``tags``: the axes, how tags are read from an answer and compared with each other.
- ``pages``: the loop over the documents, the summary files.
- ``inferred``: ``infered_taxonomy.json``, its nodes and its checks.
- ``grow``: how the tags of the documents make it grow.
- ``edits``: the changes a person or Taxon makes to it.
- ``export``: every URL of the run with its nodes.
"""
