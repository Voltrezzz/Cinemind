"""Isolated fake Supabase HTTP endpoints for actual SDK/React browser tests.

No request reaches a real Supabase project; SQL authorization is tested
separately in PostgreSQL. Never use this fixture with production accounts.
"""
import base64
import json
import time
from urllib.parse import urlsplit


class SupabaseFixture:
    URL = "https://cinemind-test.supabase.co"
    KEY = "sb_publishable_fixture_only"
    PASSWORD = "fixture-password-123"

    def __init__(self):
        self.users = {}
        self.preferences = {}
        self.friendships = {}
        self.suggestions = {}
        self.avatars = {}
        self.tokens = {}
        self.add_user("alice", "00000000-0000-4000-8000-000000000011")
        self.add_user("bob", "00000000-0000-4000-8000-000000000012")

    def add_user(self, name, uid):
        self.users[name] = {"id": uid, "aud": "authenticated", "role":"authenticated",
            "email":f"{name}@example.invalid","user_metadata":{"username":name},
            "app_metadata":{"provider":"email","providers":["email"]},"created_at":"2026-01-01T00:00:00Z"}
        self.preferences[name] = {}
        return self.users[name]

    def attach(self, context):
        context.route("**/supabase-config.json", lambda route: route.fulfill(
            status=200, json={"url": self.URL, "publishableKey": self.KEY}))
        context.route(self.URL + "/**", self.handle)

    @staticmethod
    def jwt(payload):
        encode = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
        return encode({"alg":"HS256","typ":"JWT"})+"."+encode(payload)+".Zml4dHVyZQ"

    def session(self, name):
        user = self.users[name]
        token = self.jwt({"sub": user["id"], "aud":"authenticated","role":"authenticated","exp":int(time.time())+3600})
        self.tokens[token] = name
        return {"access_token":token,"token_type":"bearer","expires_in":3600,
            "refresh_token":"fixture-refresh-"+name,"user":user}

    def handle(self, route):
        request = route.request
        path = urlsplit(request.url).path
        headers = {"access-control-allow-origin":"*","access-control-allow-methods":"GET,POST,OPTIONS",
                   "access-control-allow-headers":request.headers.get("access-control-request-headers","*")}
        def send(value=None, status=200):
            if value is None:
                route.fulfill(status=204, headers=headers)
            else:
                route.fulfill(status=status, headers=headers, json=value)
        if request.method == "OPTIONS":
            return send()
        body = request.post_data_json if request.post_data else {}
        if path == "/auth/v1/token":
            name = str(body.get("email","")).split("@")[0]
            if body.get("refresh_token"):
                name = body["refresh_token"].removeprefix("fixture-refresh-")
            if name not in self.users or (not body.get("refresh_token") and body.get("password")!=self.PASSWORD):
                return send({"message":"Invalid login credentials","error_code":"invalid_credentials"},400)
            return send(self.session(name))
        if path == "/auth/v1/signup":
            # Simulate email confirmation enabled, no session yet.
            name=body["data"]["username"]
            if len(body["password"]) < 8:
                return send({"message":"Password too short"},400)
            user=self.add_user(name,"00000000-0000-4000-8000-000000000013")
            user["user_metadata"].update(body["data"])
            return send(user)
        bearer = request.headers.get("authorization","").removeprefix("Bearer ")
        name = self.tokens.get(bearer)
        if path == "/auth/v1/logout":
            self.tokens.pop(bearer,None)
            return send()
        if path == "/auth/v1/user" and name:
            return send(self.users[name])
        rpc = path.removeprefix("/rest/v1/rpc/cinemind_")
        if rpc == "community":
            movie = body["p_movie_id"]
            ratings = [p[movie]["rating"] for p in self.preferences.values() if movie in p and p[movie]["rating"] is not None]
            return send({"count":len(ratings),"mean":sum(ratings)/len(ratings) if ratings else None,
                "distribution":[{"rating":n/2,"count":ratings.count(n/2)} for n in range(1,11)]})
        if not name:
            return send({"message":"Sign in first","code":"42501"},401)
        if rpc == "avatar":
            return send(self.avatars.get(name))
        if rpc == "save_avatar":
            self.avatars[name]=body["p_avatar"]
            return send()
        if path == "/rest/v1/cinemind_avatars" and body.get("user_id")==self.users[name]["id"]:
            self.avatars.setdefault(name,body["avatar"])
            return send()
        if rpc == "me":
            return send({"username":name,"id":self.users[name]["id"]})
        if rpc == "preferences":
            return send(list(self.preferences[name].values()))
        if rpc == "claim_guest_ratings":
            imported=preserved=0
            for key,rating in body['p_ratings'].items():
                mid=int(key);row=self.preferences[name].get(mid,{"movie_id":mid,"rating":None,"watchlisted":False,"seen":False})
                if row['rating'] is not None:preserved+=1;continue
                self.preferences[name][mid]={**row,"rating":rating,"rated_at":int(time.time()),"updated_at":int(time.time())};imported+=1
            return send({"imported":imported,"preserved":preserved})
        if rpc == "friend_ratings":
            result=[]
            for pair,(_,accepted) in self.friendships.items():
                if name not in pair or not accepted:continue
                other=next(x for x in pair if x!=name);rating=self.preferences[other].get(body['p_movie_id'],{}).get('rating')
                if rating is not None:result.append({'username':other,'rating':rating})
            return send(result)
        if rpc == "save_preference":
            row={"movie_id":body["p_movie_id"],"rating":body["p_rating"],"watchlisted":body["p_watchlisted"],"seen":body["p_seen"],"rated_at":int(time.time()) if body['p_rating'] is not None else None,"updated_at":int(time.time())}
            if row["rating"] is None and not row["watchlisted"] and not row["seen"]:
                self.preferences[name].pop(row["movie_id"],None)
            else:
                self.preferences[name][row["movie_id"]]=row
            return send()
        if rpc == "friend":
            other=body["p_username"].lower()
            pair=tuple(sorted((name,other)))
            if body["p_action"]=="request":
                self.friendships.setdefault(pair,(name,False))
            elif body["p_action"]=="accept":
                self.friendships[pair]=(self.friendships[pair][0],True)
            else:
                self.friendships.pop(pair,None)
                self.suggestions={k:v for k,v in self.suggestions.items() if tuple(sorted(k[:2]))!=pair}
            return send()
        if rpc == "suggest_film":
            other=body["p_username"]
            self.suggestions[(name,other,body["p_movie_id"])]=int(time.time())
            return send()
        if rpc == "social":
            friends=[];activity=[];suggestions=[]
            for pair,(requester,accepted) in self.friendships.items():
                if name not in pair:continue
                other=next(x for x in pair if x!=name)
                friends.append({"username":other,"status":"accepted" if accepted else "outgoing" if requester==name else "incoming"})
                if accepted:
                    activity.extend({"username":other,"movie_id":row["movie_id"],"rating":row["rating"],"seen":row["seen"],"updated_at":int(time.time())}
                        for row in self.preferences[other].values() if row["rating"] is not None or row["seen"])
                    suggestions.extend({"username":sender,"movie_id":movie,"updated_at":stamp}
                        for (sender,recipient,movie),stamp in self.suggestions.items() if sender==other and recipient==name)
            return send({"friends":friends,"activity":activity,"suggestions":suggestions})
        return send({"message":"Unexpected fixture request: "+path},404)


def login(page, name, panel_open=False):
    from playwright.sync_api import expect
    if not panel_open:
        page.get_by_role("button", name="Sign in", exact=True).click()
    panel=page.get_by_role("region", name="Account")
    panel.get_by_label("Email", exact=True).fill(f"{name}@example.invalid")
    panel.get_by_label("Password", exact=True).fill(SupabaseFixture.PASSWORD)
    panel.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("button",name=name,exact=True)).to_be_visible()
