<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="InverseWorld" src="assets/wordmark.svg" width="420">
  </picture>
</p>

<p align="center">
  <strong>Can AI Solve Seemingly Impossible Inverse Problems in the Physical World?</strong>
</p>

<p align="center">
  <a href="paper.pdf"><img src="assets/nav/paper.svg" alt="Paper (PDF)" height="34"></a>
  <a href="https://huggingface.co/datasets/CongminZ/InverseWorld"><img src="assets/nav/dataset.svg" alt="Dataset" height="34"></a>
  <a href="#quick-start"><img src="assets/nav/quick-start.svg" alt="Quick start" height="34"></a>
  <a href="docs/evaluation.md"><img src="assets/nav/guide.svg" alt="Guide" height="34"></a>
  <a href="#save-and-score"><img src="assets/nav/scoring.svg" alt="Scoring" height="34"></a>
  <a href="README.zh-CN.md"><img src="assets/nav/language.svg" alt="中文" height="34"></a>
</p>

<p align="center">
  <a href="https://inverse-world.github.io/InverseWorld/">Project website</a> ·
  <a href="https://inverse-world.github.io/InverseWorld/#leaderboard">Leaderboard</a> ·
  <a href="#call-for-problems"><strong>Call for Problems</strong></a> ·
  <a href="#features-and-roadmap">Roadmap</a> ·
  <a href="#citation">Cite</a>
</p>

<p align="center">Can you identify a <strong>film</strong> from light on a curtain? Can you locate a <strong>hidden peg</strong> from a ball’s path?</p>

![Two synthetic examples. A curtain reflects light from a screen outside the frame. A pendulum follows a solid path that bends away from its dashed free swing near three possible peg locations.](assets/traces.svg)

<details>
<summary><strong>Try it</strong> · Where is the peg, A, B or C?</summary>

**B.** The dashed line in the puzzle shows how the ball would swing freely. Once the string catches a peg, the ball swings in a tighter arc. Fit a circle to that arc and its center falls on B.

<p align="center">
  <img src="assets/pendulum.svg" width="445" alt="The first arc is centered on the support. The shorter orange arc is centered on peg B.">
</p>

Both scenes are synthetic illustrations. The puzzle was created for this page and is separate from the evaluation set.

</details>

## Inverse physical reasoning

**InverseWorld** tests how well a model can infer hidden objects and events from the traces they leave in images, audio and video. Each of the **100 problems across 31 task families** specifies what to recover. The model decides what to measure. For the two videos illustrated above, a model might track the timing of color changes on the curtain or measure the curvature of the ball’s path.

| Recovery target | Example question |
| --- | --- |
| **Semantic&nbsp;content**<br><sub>11 families · 37 questions</sub> | Can you recover a typed word from hand movements and keystroke sounds? |
| **Spatial&nbsp;configuration**<br><sub>7 families · 27 questions</sub> | Could one distant light source cast all the shadows in this photo? |
| **Event&nbsp;dynamics**<br><sub>8 families · 22 questions</sub> | Which of two cracks formed first, given only the final pattern? |
| **Object&nbsp;attributes**<br><sub>5 families · 14 questions</sub> | Can you estimate water temperature from the sound of a pour? |

<details>
<summary>Explore all 31 task families</summary>

- **Semantic content** — torn documents, typed text, handwriting, calculator input, lip reading, muted performances, mixed pen sounds, film reflections, dial tones, silent singing and tabletop piano.
- **Spatial configuration** — route geometry, shadow consistency, crease geometry, hidden pegs, internal cavities, card positions and folded forms.
- **Event dynamics** — table tennis scores, computer activity, occluded actions, crack order, game reconstruction, finger movements, javelin range and shuttlecock flight.
- **Object attributes** — water temperature, vehicle identity, container contents, food identity and counting objects by sound.

</details>

## Call for Problems

A boat has left the frame. Could its wake reveal which way it turned? We welcome ideas for inverse problems where a model must work out **what to measure** to recover something hidden.

- **Share an idea** in a [public GitHub issue](https://github.com/inverse-world/InverseWorld/issues/new?template=problem-idea.yml). Describe what the model observes and what it should infer. No recording needed.
- **Submit a complete problem** privately by email to [desp.zcm@sjtu.edu.cn](mailto:desp.zcm@sjtu.edu.cn?subject=%5BInverseWorld%5D%20Problem%20submission&body=Problem%20title%20%E2%80%94%20%0A%0AQuestion%20and%20materials%20for%20the%20model%20%E2%80%94%20%0A%0AWhat%20physical%20trace%20could%20reveal%20the%20target%3F%20%E2%80%94%20%0A%0AReference%20answer%20and%20how%20you%20verified%20it%20%28private%29%20%E2%80%94%20%0A%0ASource%20and%20permission%20to%20share%20%E2%80%94%20%0A%0APreferred%20credit%20%28optional%29%20%E2%80%94%20). Send the question and observation separately from the answer and verification evidence. Keep answers and raw files out of public issues.

### Contributor Credit

We value and recognize the contributions of our community. Contributors whose problems are included in InverseWorld will be credited as **Data Contributors** in the corresponding dataset release.

[Submission guide and example](CONTRIBUTING.md) · [Browse community ideas](https://github.com/inverse-world/InverseWorld/issues?q=is%3Aissue%20%22Problem%20idea%22%20in%3Atitle)

## Features and roadmap

- [x] Explore sample problems and compare eight models on the [interactive website](https://inverse-world.github.io/InverseWorld/).
- [x] Run models locally, resume interrupted runs and score answers with the [evaluation toolkit](docs/evaluation.md).
- [x] Propose problems and request features through dedicated GitHub forms.

**TODO · Open for discussion**

- [ ] Add task families built around new physical traces suggested by contributors.
- [ ] Build a local tool to flag possible answer leaks in file names, metadata and media tracks.
- [ ] Let contributors share reproducible model runs for leaderboard review.

[Suggest a feature](https://github.com/inverse-world/InverseWorld/issues/new?template=feature-request.yml) · [View open issues](https://github.com/inverse-world/InverseWorld/issues)

## Quick start

With **Python 3.9+**, check the input pipeline on a synthetic image. This step needs no model key or dataset access.

```bash
git clone https://github.com/inverse-world/InverseWorld.git
cd InverseWorld
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python examples/make_demo.py
python run.py --backend gateway --data data/demo --check
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. Generate the demo once. The check should report **one question, one image and three planned rounds**. [Run and score the demo with your own model →](docs/evaluation.md#try-one-api-call)

## Run a dataset

The [full dataset](https://huggingface.co/datasets/CongminZ/InverseWorld) is private. With read access, run `hf auth login` or set `HF_TOKEN`. The following commands download the English prompts and media, then check them locally without calling a model.

```bash
python run.py --download-only
python run.py --backend gateway --check
```

Both routes can incur API charges. Check that your provider supports the required media and tools before starting a full run.

| Setup | One attempt per question |
| --- | --- |
| [Agent with tools](native/README.md) | `python run.py --model kimi --official --trials 1` |
| [Claude Code with a selected model](native/README.md) | `python run.py --model glm --harness cc --trials 1` |
| [Direct Chat Completions](docs/evaluation.md#try-one-api-call) | `python run.py --backend gateway --trials 1` |

In the [main experiment](paper.pdf), each model gets **one attempt per question** in its coding environment. The direct route returns text and cannot run local tools or collect generated files. Record the model, harness and media settings alongside every score.

For a three-round experiment, replace `--trials 1` with `--one-round` and repeat the command once per round. Choose a fresh output directory with `--out` when changing the trial count. Rerun the same command to resume. [Run options and data formats →](docs/evaluation.md#run-and-resume)

## Save and score

The runner saves each answer to `responses.jsonl`. Once **all planned answers** are saved, it fetches the matching references, rubrics and scoring parameters from Hugging Face. The [local scorer](bench/score.py) grades the responses without a judge API. Use `--no-score` to defer the download and grading.

| Metric | What it measures |
| --- | --- |
| **Pass@1** | Share of responses earning full credit. With one round this is the paper's success rate (SR). |
| **Avg. Score** | Mean score across questions, including partial credit for recovered details. |
| **Pass@k** and **k/k Success** | Share of questions solved at least once or in every round, respectively. |

Find per-answer scores in `scores.jsonl` and aggregate metrics in `summary.csv`. Check `pending.csv` for unresolved answers before reporting results.

For unresolved submissions, [optional LLM-as-a-judge review](docs/judge.md) uses a [fixed prompt](docs/judge-prompt.md). The guide reports a separate 70-submission follow-up. The default scorer makes no judge calls.

[Re-score saved answers](docs/evaluation.md#review-and-re-score) · [Combine or export runs](docs/evaluation.md#combine-and-export) · [Harness configuration](native/README.md)

## Citation

If you use InverseWorld in your research, please cite our [paper](paper.pdf). [Copy BibTeX on the website](https://inverse-world.github.io/InverseWorld/#citation) or [download the .bib file](https://inverse-world.github.io/InverseWorld/assets/inverseworld.bib).

```bibtex
@misc{zheng2026inverseworld,
  title  = {{InverseWorld}: Can {AI} Solve Seemingly Impossible
            Inverse Problems in the Physical World?},
  author = {Zheng, Congmin and Zhu, Jiachen and Shan, Rong and
            Lin, Yidan and Chen, Jingru and Lin, Yuhao and
            Ma, Xinbei and Li, Jiaze and Zhang, Weiming and
            Yao, Zhiyuan and Zhou, Chenyu and Yu, Yong and
            Liu, Weiwen and Lin, Jianghao and Zhang, Weinan},
  year   = {2026},
  howpublished = {\url{https://inverse-world.github.io/InverseWorld/}}
}
```
