"""Recognize when a provider has run out of tokens, credit, or requests."""

import re


# Context-length errors also mention tokens and limits, so match only account limits.
QUOTA_MESSAGE = re.compile(
    r"insufficient[_ ](?:quota|balance|credits?|funds)|credit balance is too low|"
    r"out of (?:credits?|quota|extra usage)|exceeded your (?:current |monthly )?(?:quota|usage)|"
    r"quota (?:has been )?(?:exceeded|exhausted|reached)|exhausted your (?:capacity|quota)|"
    r"resource[_ ]?(?:has been )?exhausted|usage[_ ]?limit|spending limit|"
    r"hit your (?:[\w-]+ )*limit|(?:hour|daily|weekly|monthly|session) limit reached|"
    r"rate[_ -]?limit|too many requests",
    re.IGNORECASE,
)


class QuotaExceeded(RuntimeError):
    """The provider refused the request because an account limit was reached."""


def is_quota_message(text):
    return bool(QUOTA_MESSAGE.search(text))


def is_quota_error(error):
    return isinstance(error, QuotaExceeded) or is_quota_message(str(error))
