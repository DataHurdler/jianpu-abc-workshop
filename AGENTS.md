# For any AI agent working here

This repository turns Chinese music in number notation (简谱, jianpu) into ABC notation. Before doing
anything, read these, in this order:

1. `CLAUDE.md`: the editor's decisions. They win over everything else.
2. `.claude/skills/transcribe-jianpu/SKILL.md`: the steps, the checks, and what to report. The folder
   name comes from Claude Code; the instructions are for any agent that can look at pictures, edit
   files, and run programs.
3. `docs/jianpu-text-format.md` and `docs/jianpu-to-abc.md`: how to type a page, and what the signs mean.

Three rules matter most:

- Type what the page shows. A doubtful reading gets a mark and a question for the editor, never a guess
  in silence.
- Only a person who has compared a score with the page can call it proofread.
- Working files go in `tmp/`, which git ignores. Scans stay out of git.
