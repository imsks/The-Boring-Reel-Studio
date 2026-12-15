# Contributing

Thanks for helping make reel editing effortless for every creator. [docs/TECHNICAL.md](docs/TECHNICAL.md) explains
how everything fits together.

## Set up and test

```bash
git clone <your fork> the-boring-reel-studio && cd the-boring-reel-studio
scripts/setup.sh --no-voice --no-clone      # the editing pipeline only (fast); `make` installs everything
uv pip install --python .venv/bin/python -e ".[dev]"
make test                                   # ruff + docs in sync + pytest + renderer typecheck
```

## Where things go

| You want to | Change |
|---|---|
| add a look | `styles/<name>.json` (copy the closest one; set `use_when`) |
| add an overlay component | a TSX file in `renderer/src/overlays/custom/` + its entry in `custom/catalog.json`, then `./reel docs` |
| support another speech-to-text engine | a class in `reelstudio/prepare.py`, added to `TRANSCRIBERS` |
| run something after every render | a function with `@hook('<name>')` in `reelstudio/render.py` |
| add a CLI command | a `cmd_<name>` handler + its parser lines in `reelstudio/cli.py` (logic stays in a module) |

- Keep it simple: one module per concept, plain functions, no new layers. Test modules through their public
  functions; pin behaviour that must not change with a golden fixture (`tests/fixtures/`).
- The plan compiler stays pure (`compile_plan`: no files, no network).
- Ruff, line length 140. Comments only where the code needs them. `readme.md` is for everyone: plain words.

## Pull requests

- One topic per PR; say what changed and how you checked it (tests, a storyboard sheet, a partial render).
- Never commit footage, voices, faces, other people's reels, `studio.json`, `assets/voice/`, `assets/creator/`,
  `assets/sfx/`, `assets/music/` or `output/`. Videos you may share go through Git LFS (the pre-commit hook checks).
- Changes to cloning keep the consent gate ([docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md)).

Contributions are licensed under the MIT licence of this repository.

## Conduct

We follow the [Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/): be kind,
assume good intent, keep feedback about the work. Harassment, sharing someone's private information, or using this
project to imitate a real person without their consent is not accepted.

## Security

Report security problems and misuse privately: **Security -> Report a vulnerability** on this repository (not a
public issue). In scope: ways around the consent or storyboard gates, anything that could send private data
(footage, voice profiles, models, studio.json, agent logs) off the machine or into git, secrets in committed eval
logs, and unsafe archive or path handling (`reel clone import`, `reel oss export`).
