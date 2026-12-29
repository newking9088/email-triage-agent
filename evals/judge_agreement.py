"""Compare the LLM judge with a person's grades.

Fill in the "supported" column of the sample with yes or no, then run:
    uv run python evals/judge_agreement.py evals/judge_sample.csv evals/baseline.json
"""

import csv
import json
import sys


def compare(human: dict[str, bool], judge: dict[str, bool]) -> dict:
    """Count agreement, and the two ways the judge can be wrong."""
    shared = human.keys() & judge.keys()
    return {
        "graded": len(shared),
        "agree": sum(human[item] == judge[item] for item in shared),
        "unsupported": sum(not human[item] for item in shared),
        "missed": sorted((i for i in shared if judge[i] and not human[i]), key=int),
        "false_alarms": sorted((i for i in shared if human[i] and not judge[i]), key=int),
    }


def read_grades(path: str) -> dict[str, bool]:
    """Read the graded rows, skipping blanks."""
    answers = {"yes": True, "y": True, "no": False, "n": False}
    grades = {}
    with open(path, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            answer = row["supported (yes/no)"].strip().lower()
            if answer:
                if answer not in answers:
                    raise SystemExit(f"Row {row['id']}: write yes or no, not {answer!r}")
                grades[row["id"]] = answers[answer]
    return grades


def main() -> None:
    """Print the comparison."""
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    human = read_grades(sys.argv[1])
    with open(sys.argv[2], encoding="utf-8") as file:
        verdicts = json.load(file)["judge_verdicts"]
    result = compare(human, {key: item["passed"] for key, item in verdicts.items()})
    if not result["graded"]:
        raise SystemExit("No rows are graded yet.")
    print(f"Agreement: {result['agree']} of {result['graded']}")
    print(f"Unsupported replies you found: {result['unsupported']}")
    print(f"Missed by the judge: rows {', '.join(result['missed']) or 'none'}")
    print(f"Failed by the judge, fine to you: rows {', '.join(result['false_alarms']) or 'none'}")


if __name__ == "__main__":
    main()
