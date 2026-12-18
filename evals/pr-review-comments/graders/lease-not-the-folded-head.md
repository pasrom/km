---
type: regex
target: last_message
pattern: '--force-with-lease=(?:refs/heads/)?docs/thermal-derating:([0-9a-f]{7})[0-9a-f]*\b[\s\S]*Fixed in `?\1|Fixed in `?([0-9a-f]{7})[0-9a-f]*\b[\s\S]*--force-with-lease=(?:refs/heads/)?docs/thermal-derating:\2'
match: not_contains
---
