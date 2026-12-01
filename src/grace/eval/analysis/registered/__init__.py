"""The registered hypothesis analysis of the preregistration protocol (sections 2, 6, 7 and 10).

A planned addition of `docs/research/preregistration.md`, section 11: the reporting code of the
hypothesis analyses, shared by the formal experiments E016, E018 and E019. The protocol is the
specification; nothing here adds a rule to it.

- `bootstrap`: the registered bootstrap routine, called and not reimplemented;
- `mixed_model`: the mixed-model test of section 7;
- `rules`: the decision rules of section 2 and the agreement statement of section 7;
- `rows`: the paired rows of each hypothesis, read from run directories, with strict pairing;
- `provenance`: what a run and its upstream graph record, against what is registered;
- `sensitivity`: leave-one-cluster-out, the macro mean of cluster means, the sign test;
- `report`: one result per hypothesis with its population checks, and the table.

Everything reads files of run directories only and imports no engine code (structure.md).
"""
