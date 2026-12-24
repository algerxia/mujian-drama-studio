"""验证素材在 PostgreSQL 与 Neo4j 中的挂靠情况。"""
import subprocess

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
queries = {
    "project_assets": f"MATCH (p:Project {{id:'{pid}'}})-[:HAS_ASSET]->(a:Asset) RETURN count(a) AS c",
    "entity_links": f"MATCH (e:Entity)-[r:HAS_ASSET]->(a:Asset {{projectId:'{pid}'}}) RETURN count(DISTINCT e) AS entities, count(r) AS rels",
    "sample_entity": "MATCH (e:Entity {id:'ent38bc9969ce784797969552118f608678'}) RETURN e.name AS name, e.assetId AS asset_id, e.assetImageUrl AS image_url, e.assetType AS type",
    "sample_path": (
        f"MATCH (n:Novel)-[:HAS_PROJECT]->(p:Project {{id:'{pid}'}})-[:HAS_ASSET]->(a:Asset)"
        "<-[:HAS_ASSET]-(e:Entity) RETURN e.name AS entity, a.name AS asset, a.imageUrl AS image LIMIT 3"
    ),
}
for name, q in queries.items():
    out = subprocess.run(
        ["docker", "exec", "drama_neo4j", "cypher-shell", "-u", "neo4j", "-p", "drama_password", "--format", "plain", q],
        capture_output=True,
        text=True,
    )
    print("===", name)
    print((out.stdout or out.stderr).strip()[:800])
r = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
print("assets", r["stats"])
