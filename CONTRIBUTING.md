# Contributing

This repository is a one-way snapshot of a private codebase. Issues and pull requests are welcome for bugs, docs, and example experiments. Larger changes may be re-applied from the private tree on the next sync, which replaces the tree in a single commit named `Sync from upstream <sha>`.

## Develop

```sh
make install
make test
make lint
```

Format with `make fmt` before you open a pull request. Python 3.11 and 3.12 are both supported. The Docker image uses 3.12.

Do not commit `.env` or API keys. `.env.example` holds empty placeholders.
