from agents import affordability, market_research, strategist, valuation
from agents.base import LLM
from llm.client import complete
from research.search import Search, serper_search


def run_committee(application: dict, *, llm: LLM = complete,
                  search: Search = serper_search) -> dict:
    steps = [
        affordability.assess(application, llm=llm),
        valuation.assess(application, llm=llm),
        market_research.assess(llm=llm, search=search),
    ]
    final = strategist.assess(steps, llm=llm)
    steps.append(final)
    return {
        "decision": final["output"]["decision"],
        "creditMemo": final["output"]["creditMemo"],
        "isStub": False,
        "steps": steps,
    }


if __name__ == "__main__":
    import json

    from common.tests import backend_dict

    application = backend_dict(valuation={"estimate": 380000, "low": 360000,
                                          "high": 400000, "modelVersion": "gbr-1"})
    result = run_committee(application)
    print(result["creditMemo"])
    print()
    print(json.dumps(result, indent=2))
