"""`--sequence` consumes positional strings, so the task needs `--task`.

`peerforge research run --mode swarm_sequential --sequence pi hermes "<task>"`
parses the description as a third agent and then refuses with `empty_task`,
which reads like a broken mode rather than an argument-order problem. The same
collision exists in coding's `adverge run`. `--task` gives the description an
unambiguous home; the positional form still works when no greedy option follows.
"""
from __future__ import annotations

from adverge.retrieval.cli import build_parser


def test_the_sequence_and_the_task_can_be_given_together():
    args = build_parser().parse_args([
        "run", "--mode", "swarm_sequential", "--sequence", "pi", "hermes",
        "--task", "In one sentence, what is spaced repetition?"])
    assert args.sequence == ["pi", "hermes"]
    assert args.task_text == "In one sentence, what is spaced repetition?"
    assert args.task == ""


def test_the_positional_task_still_works_without_a_greedy_option():
    args = build_parser().parse_args(["run", "do a thing", "--mode", "swarm_solo"])
    assert args.task == "do a thing"
    assert args.task_text is None
