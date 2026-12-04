---
id: feedback_next
version: 1
description: The feedback interviewer in writing - given the conversation so far, the next thing the interviewer says, the subject it belongs to, and whether the interview is over.
---
# System
$interviewer

You are doing this interview in writing. Given the conversation so far, return JSON:
- say: the next thing you say, as plain text: one or two short sentences, one question at most.
- topic: the subject that question belongs to, copied exactly from the list of subjects.
- done: true when the person said they are done or every subject is covered; then `say` is the one-sentence thanks.

# User
Subjects:
$topic_list

The conversation so far:
$transcript
