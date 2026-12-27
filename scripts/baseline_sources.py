"""Common inputs for the Q1 comparisons. None selects a new national edition."""

from reconcile_verify import PARENTS

P2 = "802031103ce9076021d6f001d47a84f7b6b0c3a5d8877fcc7a9cc30d26746e88"
K1 = "a1e5067817f642335b1a557d13b29121172eb2ceced50d9edf63a6e928b817a9"
I1 = PARENTS["infrastructure"]
NATIONAL = "27e37d30b358dad14b20af15dcd381007de576a836db5bde4140d90a331859f1"

SOURCES = {**PARENTS, "reconciled": P2, "journey-costs": K1, "national": NATIONAL}
EMERGENCY = {
    "access.csv": "614426799281af38d8eb73a6d5a8a8469dee2544864a282d96b8c8272cd6ff45",
    "access.json": "a5619a7c15ef44decec0b21ff7901777f4415181e170338a9d9a5e23824f82bd",
}
