# TODO

## Wave 1 — `open-awl` `v0.6.2` (`A5.7.1 -> A5.7.2 -> A5.7.3`)
- [x] **A5.7.1** — Extend `src/open_awl/logic_ast.py` with AST nodes for `CounterBox` (`CU`/`CD` + `R`/`S`/`L C#...`), `EdgeContact` (`FP`/`FN`), and `CompareBox` (`==I`, `<>I`, `>I`, `<I`, `>=I`, `<=I`, and `D`/`R` variants) while keeping unsupported STL instructions honest (`is_graphical=False`), plus unit tests in `tests/test_logic_ast.py`.
- [x] **A5.7.2** — Render `CounterBox`, `EdgeContact` (`P`/`N`), and `CompareBox` cleanly in both `render_lad_svg()` and `render_fbd_svg()` in `src/open_awl/logic_svg.py` (preserving zero wire gaps, straight 1-to-1 alignment, numeric `width`/`height`, and light/dark themes), plus unit tests in `tests/test_logic_svg.py`.
- [x] **A5.7.3** — Mirror the dossier-level `Default | All LAD | All FBD | All AWL` toolbar switcher in `src/open_awl/html_dossier.py`, sync bilingual docs (`README.md`, `README.es.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md`), verify `pytest` and `build_pages.py`, and cut annotated tag `v0.6.2`.
