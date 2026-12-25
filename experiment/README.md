# Experiment: does FoundIt's check stop wrong answers?

1. Put the clips in `experiment/clips/`, named by scene: `1.mov`, `2.mov` ... `20.mov`.
2. `questions.csv` is the kit's Questions tab. If a question changes in the kit, download that tab as CSV and replace this file, before asking anything.
3. Set `LLM_API_KEY` in the Terminal window, then run `python tools/run_experiment.py`.
   `--scene 1` runs one clip, `--max-calls` limits the AI calls (default 300).
4. Open `experiment/results/replies.csv`. "Reply before check" and "Reply after check" go in the kit's columns of the same name.

Each clip has its own database, each question is asked once, and running the command again continues where it stopped. Clips and replies are not committed to Git.

**What the check covers.** It blocks a reply that contains a clock time or number missing from the search result, or an English phrase claiming a handover or ownership. It does not check colours, places or item names, and has no Arabic phrases. A blocked reply is replaced by the composed text.
