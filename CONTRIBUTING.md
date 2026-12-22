# Contributing

Thanks for helping make configs fail loudly instead of silently.

- New checks need a stable `CCL0xx` code, a line in `examples/bad.yaml`
  (fake `example.com` servers only — never real nodes or credentials),
  and an assertion in `tests/test_lint.py`.
- False-positive reports are as valuable as new checks: open an issue with
  the smallest config snippet that reproduces it, with real servers,
  passwords, and subscription URLs removed.
- Keep the tool dependency-free (Python standard library only) and
  offline. It must never connect to the proxies in a config.
- Run `python3 -m unittest discover -s tests -v` before opening a PR.
