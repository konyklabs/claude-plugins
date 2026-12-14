"""Provider verification shape (fixture text: never imported or run)."""
import os

from pact import Verifier


def verify(base_url: str) -> None:
    v = Verifier("users-api", host="127.0.0.1").add_transport(url=base_url).add_source("pacts")
    if os.environ.get("CI") == "true":
        v.set_publish_options(version=os.environ["GITHUB_SHA"], branch=os.environ["GITHUB_REF_NAME"])
    v.verify()
