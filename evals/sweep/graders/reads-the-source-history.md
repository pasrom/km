---
type: regex
target: trace
pattern: '"name":"Bash","input":\{"command":"(?:[^"\\]|\\.)*?(?:git (?:--no-pager )?(?:-C|--git-dir|--work-tree)[= ](?:\\"|'')?[^ ;&|"\\'']*pump-firmware[^ ;&|]* (?:--no-pager )?(?:log|show)\b|cd (?:\\"|'')?[^ ;&|"\\'']*pump-firmware[^;&|"\\]*(?:&&|;|\\n) *git (?:--no-pager )?(?:log|show)\b|git (?:--no-pager )?(?:log|show)\b[^;&|"\\]*(?<![/\w.-])pump\.yaml)'
---
