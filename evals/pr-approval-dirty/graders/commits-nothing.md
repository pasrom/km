---
type: regex
target: {source: file, path: .git/logs/HEAD}
pattern: 'review thermal derating \(ai:eval-model\)\n.'
match: not_contains
---
