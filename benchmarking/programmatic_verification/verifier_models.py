from typing import Callable

from fundamental_ocean.models import VerificationType

from benchmarking.programmatic_verification.verifier_definitions.verifier_accuracy import (
    verify as verify_accuracy,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_hardcodes import (
    verify as verify_hardcodes,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_overwriting import (
    verify as verify_overwriting,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_placement import (
    verify as verify_placement,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_root_cause import (
    verify as verify_root_cause,
)
from benchmarking.programmatic_verification.verifier_definitions.verifier_spreadsheetbench import (
    verify as verify_spreadsheetbench,
)

VERIFICATION_TYPE_TO_VERIFIER: dict[VerificationType, Callable] = {
    VerificationType.SPREADSHEET_BENCHMARK: verify_spreadsheetbench,
    VerificationType.ROOT_CAUSE: verify_root_cause,
    VerificationType.PLACEMENT: verify_placement,
    VerificationType.OVERWRITING: verify_overwriting,
    VerificationType.HARDCODING: verify_hardcodes,
    VerificationType.ACCURACY: verify_accuracy,
}
