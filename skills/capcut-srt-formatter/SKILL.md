---
name: capcut-srt-formatter
description: Merges fragmented speech-to-text SRT subtitle blocks (for example CapCut auto-captions) into complete, grammatically correct sentences of 5 to 8 seconds with correct timestamps. Use when the user provides an SRT with very short fragmented lines, asks to merge CapCut subtitles or fix a speech-to-text subtitle file, or wants subtitles as whole sentences for video generation prompts.
---

# CapCut SRT Formatter

## Summary

Merges fragmented, meaningless SRT subtitle blocks into coherent, grammatically correct sentences with appropriate durations and logical timestamps.

## When to Use

  - The user provides an SRT file with very short, fragmented text lines.
  - The user specifically asks to merge CapCut subtitles or fix speech-to-text subtitle files.
  - The user wants subtitles combined into complete sentences for video generation prompts.

## Steps

1.  **Meaningful Sentences**: Merge fragmented text into logical, grammatically correct sentences. Capitalize correctly, use proper punctuation, and fix any obvious speech-to-text (STT) typos.
2.  **Duration Target**: Aim for 5 to 8 seconds per merged subtitle block. You may extend this up to a maximum of 10 seconds if necessary to preserve the complete meaning of the sentence.
3.  **Timestamps**: Set the Start Time of the new block to the Start Time of the *first* fragment in the merged sentence. Set the End Time to the End Time of the *last* fragment in that sentence.
4.  **Index Structure**: Re-index the final SRT blocks sequentially (1, 2, 3, etc.).
5.  **Strict Output**: ALWAYS output the resulting SRT formatted as a file. Present the final formatted SRT content inside a markdown code block containing the `.srt` filename (e.g. `filename.srt`) so the user can easily download or copy it as a file. Do not include introductory text, conversational filler, or explanations.

## Gotchas

  - Ensure the timestamp format strictly adheres to standard SRT format (`HH:MM:SS,mmm --> HH:MM:SS,mmm`).
  - Ensure no conversational filler or markdown conversational text is added outside the file code block.
