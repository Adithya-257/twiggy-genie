"""Interactive live Groq + MCP smoke test. Start the server first."""
import json
import os
import httpx

def main():
    base=os.getenv("TWIGGY_TEST_URL","http://localhost:8000").rstrip("/")
    profile={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}
    try:
        with httpx.Client(base_url=base,trust_env=False,timeout=120) as h:
            response=h.post("/api/eval/token",json=profile)
            response.raise_for_status()
            headers={"Authorization":"Bearer "+response.json()["token"]}
            print("Genie | Bengaluru | Vegetarian | No peanuts | ₹500 budget")
            print("Type a request, 'yes' after an order preview, or 'exit' to leave. Orders are simulated.")
            while True:
                text=input("\nYou: ").strip()
                if text.lower() in {"exit","quit"}: break
                if not text: continue
                with h.stream("POST","/api/chat/stream",headers=headers,json={"message":text}) as r:
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if not line.startswith("data: "): continue
                        event=json.loads(line[6:])
                        kind=event["type"]
                        if kind=="tool_start": print(f"  → {event['tool']} {event.get('arguments',{})}")
                        elif kind=="tool_result":
                            print(f"  {'OK' if event['ok'] else 'Rejected'}: {event['tool']}")
                        elif kind=="final":
                            print("\nGenie:",event["reply"])
                            print("  Usage:",event["usage"])
    except (httpx.HTTPError, KeyboardInterrupt) as exc:
        print("\nConnection stopped:",str(exc))
if __name__=="__main__": main()
