import asyncio, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from approval import make_token
#test_mcp.py teste le serveur MCP : lecture, création approuvée, doublon, jeton invalide, accès refusé.

async def main():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print("Outils :", [t.name for t in (await s.list_tools()).tools])

            async def appel(nom, args):
                res = await s.call_tool(nom, args)
                print(nom, "->", res.content[0].text[:200])

            await appel("get_equipment_history", {"equipment_id": "POMPE-01"})
            await appel("get_open_tickets", {"equipment_id": "MOTEUR-02"})

            titre, desc = "Remplacer le joint", "Fuite constatée"
            jeton = make_token("technicien1", "POMPE-01", titre, desc)
            base = {"equipment_id": "POMPE-01", "title": titre, "description": desc}

            print("\n1. Création avec jeton valide")
            await appel("create_ticket", {**base, "approval_token": jeton})
            print("\n2. Même demande : doublon")
            await appel("create_ticket", {**base, "approval_token": jeton})
            print("\n3. Contenu modifié, ancien jeton : refus")
            await appel("create_ticket", {**base, "description": "Autre texte", "approval_token": jeton})
            print("\n4. Sans jeton : refus")
            await appel("create_ticket", {**base, "approval_token": ""})
            print("\n5. technicien2 sur POMPE-01 : refus")
            jeton2 = make_token("technicien2", "POMPE-01", titre, desc)
            await appel("create_ticket", {**base, "approval_token": jeton2})

asyncio.run(main())