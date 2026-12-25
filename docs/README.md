# InverseWorld

*Can AI Solve Seemingly Impossible Inverse Problems in the Physical World?*

Open `index.html` in a current browser. For a local preview with captions and video seeking, run `node preview.cjs` in this folder and open `http://127.0.0.1:8080/`. The site has no build step, API key, analytics or external font dependencies. To host it, serve the folder as static files.

## Project links

The **Call for Problems** button jumps to the submission guide on the homepage. Below it, **Paper** opens the included PDF, **Code** opens the [GitHub repository](https://github.com/inverse-world/InverseWorld) and **Data** opens [InverseWorld on Hugging Face](https://huggingface.co/datasets/CongminZ/InverseWorld). The arXiv icon opens the repository's `paper.pdf` until the arXiv record is available. When updating a project URL, edit `links.js` and the corresponding fallback links in `index.html`.

## Community and citation

The Community section links to the public problem and feature forms under `.github/ISSUE_TEMPLATE/`. Complete submissions go to the contact in `CONTRIBUTING.md` by email. Keep the address in the issue form, both repository READMEs and the website in sync.

The downloadable BibTeX lives in `assets/inverseworld.bib`. When publication details change, update it together with the citation in `index.html`, both repository READMEs and `CITATION.cff`. The copy button uses the displayed entry.

## Content

- `assets/InverseWorld.pdf` contains the 23-page paper from the repository root.
- `assets/InverseWorld.mp4` is the 32-second, 1080p web version of the launch film. The captions are in `assets/en.vtt`.
- `catalog.js` indexes 100 questions in 31 task families, grouped by the four recovery targets in Table 2. It includes 12 examples with media. The first four covers illustrate the tasks using artwork from the film. Open an example for the question and evidence. The pendulum interaction is a separate illustration.
- `results.js` contains the eight rows of Table 3. Download CSV exports all 64 scores in paper order. Select a metric heading to sort. On smaller screens, select a difficulty to switch columns.
- The interactive resource plots use average scores from Table 3 and horizontal positions from Figure 4. The paper reports the axes on a log scale. The site does not infer exact usage totals from the figure. Select a model logo or name to highlight that system in both plots. The logos use vector paths from the paper.
- The coverage graphic groups questions by the highest credit any model earned on its first attempt. The dots represent counts, not question IDs. The follow-up experiments concern GPT-6.3 Astra.

## Credits

The benchmark team supplied the sample materials and the original leaderboard and comparison figure. The soil image is adapted from [Jiang et al. (2022), Fig. 4F](https://doi.org/10.3389/feart.2022.915478) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It was cropped and labeled. The pendulum sample is adapted from Little and Gureckis (2024). Model and product marks belong to their respective owners. Inter, Newsreader and IBM Plex Mono are included with the accompanying OFL notices in `assets/fonts/`.
