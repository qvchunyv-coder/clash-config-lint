# Changelog

## 0.1.0 - 2026-12-22

- Initial release: offline reference-integrity checker for Clash / Mihomo
  YAML configs, Python standard library only.
- Checks duplicate proxy/group names, unknown group members, unknown rule
  targets, missing or misplaced `MATCH` rule, missing proxy fields,
  invalid ports, and empty proxy-groups.
- Block-style and flow-style (`[a, b]`, `{name: x, ...}`) parsing for the
  checked sections; text and JSON output; CI workflow; good/bad example
  configs; unit tests.
