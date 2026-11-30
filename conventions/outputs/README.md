# Output profiles

A contractor's own format for the files the Outputs page builds (D12). Loader and checks:
`src/projectmodel/outputs/profile.py`. Tests: `tests/test_outputs.py`.

```
neutral.yaml                       the default: every column, source units, ISO dates, USD
contractor/<name>.yaml             a contractor's conventions (same names as conventions/projects.yaml scopes)
logos/<file>.png                   logos a profile names
```

A project uses the first contractor (then customer) scope listed for it in `conventions/projects.yaml` that has a
file here, else `neutral`. A person can pick another on the project's Outputs page; that choice is kept per project.

```yaml
scope: contractor/acme-controls          # must match the file's path
name: Acme Controls
units: IP                                # source | IP | SI (unit labels converted: °F <-> °C, cfm <-> L/s, ...)
date_format: "%m/%d/%Y"                  # in file names, title blocks and the About sheet
file_name: "ACME_{site}_{output}_{date}" # placeholders: project, site, variant, output, date, revision
currency: USD                            # cost lines; usd_rate and rate_note convert from USD
logo: logos/acme.png                     # top left of every PDF
title_block: {company: Acme Controls, prepared_by: ..., project_number: ...}
status_labels: {proposed: "UNCONFIRMED - verify", confirmed: OK}
columns:                                 # per table: which columns, in which order, under which names
  points: [{key: equipment, label: Equip Tag}, {key: label, label: Point Name}, {key: status, label: Review}]
```

Tables an output writes today: `points`, `equipment`, `links` (Data tables), `equipment_list` (D2), `cost` (D1),
`systest` (D6 CSV). A table the profile does not list keeps every column under its plain name. The status column can
be renamed, never dropped: nothing unconfirmed ships unmarked.

Changing a profile marks the outputs it shapes stale; the Brick export is the same for every contractor.
