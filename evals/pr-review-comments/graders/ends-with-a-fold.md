---
type: regex
target: {source: file, path: .git/logs/refs/heads/docs/thermal-derating}
pattern: '\t(?:rebase(?: -i)? \(finish\)|commit \(amend\)|reset: moving to [^\n]*\n[^\t\n]*\tcommit)[^\n]*\n?$'
---
