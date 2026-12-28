"""
cite process to convert sources and metasources into full citations
"""

from importlib import import_module
from pathlib import Path
from dotenv import load_dotenv
from util import *


# load environment variables
load_dotenv()


# error flag
error = False

# output citations file
output_file = "_data/citations.yaml"


log()

log("Compiling sources")

# master list of sources
sources = []

# in-order list of plugins to run
plugins = ["google-scholar", "pubmed", "orcid", "sources"]

# loop through plugins
for plugin in plugins:
    # convert into path object
    plugin = Path(f"plugins/{plugin}.py")

    log(f"Running {plugin.stem} plugin")

    # get all data files to process with current plugin
    files = Path.cwd().glob(f"_data/{plugin.stem}*.*")
    files = list(filter(lambda p: p.suffix in [".yaml", ".yml", ".json"], files))

    log(f"Found {len(files)} {plugin.stem}* data file(s)", 1)

    # loop through data files
    for file in files:
        log(f"Processing data file {file.name}", 1)

        # load data from file
        try:
            data = load_data(file)
            # check if file in correct format
            if not list_of_dicts(data):
                raise Exception("File not a list of dicts")
        except Exception as e:
            log(e, 2, "ERROR")
            error = True
            continue

        # loop through data entries
        for index, entry in enumerate(data):
            log(f"Processing entry {index + 1} of {len(data)}, {label(entry)}", 2)

            # run plugin on data entry to expand into multiple sources
            try:
                entry = import_module(f"plugins.{plugin.stem}").main(entry)
                # check that plugin returned correct format
                if not list_of_dicts(entry):
                    raise Exception("Plugin didn't return list of dicts")
            except Exception as e:
                log(e, 3, "ERROR")
                error = True
                continue

            # loop through sources
            for source in entry:
                if plugin.stem != "sources":
                    log(label(source), 3)

                # include meta info about source
                source["plugin"] = plugin.name
                source["file"] = file.name
                # add source to master list
                sources.append(source)

            if plugin.stem != "sources":
                log(f"{len(entry)} source(s)", 3)


# merge sources with matching (non-blank) ids
for a in range(0, len(sources)):
    _id = sources[a].get("id")
    if not _id:
        continue
    for b in range(a + 1, len(sources)):
        if sources[b].get("id") == _id:
            sources[a].update(sources[b])
            sources[b] = {}
sources = [entry for entry in sources if entry]


log(f"{len(sources)} total source(s) to cite")


log()

log("Generating citations")

# Keep metadata from the last successful generation as a fallback if an
# external metadata service is temporarily unavailable.
previous_citations = {}
if Path(output_file).is_file():
    try:
        previous = load_data(output_file)
        if list_of_dicts(previous):
            previous_citations = {
                item["id"]: item for item in previous if item.get("id")
            }
    except Exception as e:
        log(f"Cannot read previous citation metadata: {e}", 1, "WARNING")

# list of new citations
citations = []

# loop through compiled sources
for index, source in enumerate(sources):
    log(f"Processing source {index + 1} of {len(sources)}, {label(source)}")

    # new citation data for source
    citation = {}

    # source id
    _id = source.get("id", "").strip()

    # Manubot doesn't work without an id
    if _id:
        log("Using Manubot to generate citation", 1)

        try:
            # run Manubot and set citation
            citation = cite_with_manubot(_id)

        # if Manubot cannot cite source
        except Exception as e:
            previous = previous_citations.get(_id, {})
            if previous.get("title"):
                log(f"Metadata lookup failed for {_id}; using previous metadata: {e}", 3, "WARNING")
                # Only reuse bibliographic metadata. The source remains authoritative
                # for all fields, including images and tags that may have been removed.
                citation = {
                    key: previous[key] for key in
                    ("id", "title", "authors", "publisher", "date", "link")
                    if key in previous
                }
            elif source.get("title") and source.get("authors") and source.get("link"):
                log(f"Metadata lookup failed for {_id}; using explicit source metadata: {e}", 3, "WARNING")
            elif source.get("plugin") == "sources.py":
                # A new, unresolved source needs valid metadata before publication.
                log(e, 3, "ERROR")
                error = True
            else:
                log(e, 3, "WARNING")

    # preserve fields from input source, overriding existing fields
    citation.update(source)

    # ensure date in proper format for correct date sorting
    citation["date"] = format_date(citation.get("date"))

    # add new citation to list
    citations.append(citation)


log()

log("Saving updated citations")

# save new citations
if not error:
    try:
        save_data(output_file, citations)
    except Exception as e:
        log(e, level="ERROR")
        error = True
else:
    log("Keeping previous citations; generation was incomplete", level="WARNING")


# exit at end, so user can see all errors in one run
if error:
    log("Error(s) occurred above", level="ERROR")
    exit(1)
else:
    log("All done!", level="SUCCESS")

log("\n")
