# clash-config-lint

**Catch broken references in a Clash / Mihomo config before you import it.**

A proxy-group that references a renamed node, a rule pointing at a group
that no longer exists, a `MATCH` rule that is not last — these mistakes
usually surface only after the config is loaded into a client, where they
fail silently or route traffic somewhere unexpected. `clash-config-lint`
checks the structural integrity of the config offline, in milliseconds,
with zero dependencies (Python standard library only).

## Usage

```bash
git clone https://github.com/qvchunyv-coder/clash-config-lint.git
cd clash-config-lint

python3 clash_config_lint.py path/to/config.yaml
python3 clash_config_lint.py path/to/config.yaml --json
```

Exit codes: `0` = no errors, `1` = errors found, `2` = usage error.

Try the bundled examples (all servers are fake `example.com` addresses):

```bash
python3 clash_config_lint.py examples/good.yaml   # passes
python3 clash_config_lint.py examples/bad.yaml    # flagged, exit 1
```

## What it checks

- Duplicate proxy names and duplicate proxy-group names
- Proxy-groups referencing a proxy or group that does not exist
  (built-ins such as `DIRECT`, `REJECT`, `REJECT-DROP`, `PASS`,
  `COMPATIBLE` are allowed)
- Rules whose target group does not exist
- Missing `MATCH` rule, or a `MATCH` rule that is not the last rule
- Proxies missing `name` / `type` / `server` / `port`
  (serverless types such as `direct` and `reject` are exempt)
- Non-numeric ports and ports outside 1–65535
- Empty or missing `proxy-groups`, and groups with an empty member list

Every finding carries a stable code (`CCL001`–`CCL011`) and a line number,
so it drops cleanly into CI or a pre-commit hook.

## Limitations

This tool parses only the YAML subset these configs use for the sections
it checks: top-level keys, `proxies` / `proxy-groups` list items with
`name` / `type` / `server` / `port` / `proxies` fields (block style and
flow style `[a, b]` / `{name: x, ...}`), and `rules` list items. It is
not a general YAML parser: anchors, merge keys, multi-line strings, and
`proxy-providers` / `rule-providers` contents are out of scope, and proxy
protocol options (cipher, uuid, TLS settings, …) are not validated. A
clean result means the references line up, not that the nodes work.

## Roadmap

- [ ] Resolve `proxy-providers` / `rule-providers` references
- [ ] YAML anchors and merge-key support
- [ ] Warn on unused proxies and groups
- [ ] Check `url-test` / `fallback` groups for `url` and `interval`
- [ ] SARIF output for GitHub code scanning

## 中文说明

导入 Clash / Mihomo 配置之前，先查一遍引用完整性：节点和分组有没有
重名、分组引用的节点存不存在、规则指向的分组存不存在、`MATCH`
规则在不在最后、节点缺没缺 server/port、端口合不合法。零依赖、
离线运行，报错带行号和稳定错误码，适合放进 CI 或导入前的自检脚本。
注意它只解析配置里被检查的那部分 YAML 子集，不校验节点协议参数，
查干净只代表引用对得上，不代表节点能连通。

## License

MIT
