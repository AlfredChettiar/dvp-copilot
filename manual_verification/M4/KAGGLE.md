# M4 manual check: local-model arm on a Kaggle GPU

Notebook: [`tools/kaggle/m4_local_gpu.ipynb`](../../tools/kaggle/m4_local_gpu.ipynb), how to run it in
[`tools/kaggle/README.md`](../../tools/kaggle/README.md).

- [ ] The test cell passed (`DVP_REQUIRE_CCX=1 pytest`), on ccx 2.21 or newer (`environment.json`, `ccx_version`).
- [ ] The Ollama cell printed `100% GPU` for qwen3:8b.
- [ ] Both result files exist: `<date>_local_retrieval-on.json` and `<date>_local_retrieval-off.json`, 52 rows each.
- [ ] The last cell's two tables print; Kaggle and laptop success rates are within a few requests of each other.
      Note any request that differs and why (GPU vs CPU arithmetic can change the model's path).
- [ ] Hand check one solve: open a `.bdf` + `.hwascii` pair from `solver_runs.zip` in HyperView, same as M3.
- [ ] `environment.json` and the results are committed under `bench/results/kaggle/`.

Signed off: ______ (date)
