"""D9 change impact on re-upload (plan-delivery §5): a revised document gives a diff of the graph and a list of what it
changes, exportable as a change list, the evidence for a change order.

    staging.py     the revised document read in a copy of the setup, next to the old one read the same way
    diff.py        the diff: units, points, links and sequence setpoints added, removed, changed or renamed
    impact.py      what it touches: point schedule rows, I/O plan devices, order lines, system-test scenarios,
                   graphics and 3D views, outputs
    revisions.py   the revision record, accept and reject (per item or all), the change list
    d12.py         the change list in the Outputs hub
    fixtures.py    revised Troop D documents for tests and the page's "Try a test revision"
"""
