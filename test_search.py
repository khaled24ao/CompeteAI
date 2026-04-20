from ddgs import DDGS
with DDGS() as ddgs:
    results = list(ddgs.text("Jasper AI company", max_results=3))
    print(f"Results: {len(results)}")
    for r in results:
        print(f"- {r.get('title', 'no title')[:60]}")