# Auth Testing Playbook (Stacklight)

Stacklight supports BOTH custom email/password auth and Emergent Google OAuth.
Both produce a `session_token` stored in `db.user_sessions`. The token is returned in the
response body AND set as an httpOnly cookie. Frontend uses `Authorization: Bearer <token>`
(from localStorage) as the primary mechanism.

## Seeded admin
- Email: admin@stacklight.io
- Password: Stacklight!2025

## API tests
```
API=https://paid-feature-module.preview.emergentagent.com
# Login
TOKEN=$(curl -s -X POST $API/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"admin@stacklight.io","password":"Stacklight!2025"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
# Me
curl -s $API/api/auth/me -H "Authorization: Bearer $TOKEN"
# Create a tool
curl -s -X POST $API/api/tools -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"Acme Copilot","vendor":"Acme","use_case_category":"General productivity / content drafting","data_inputs":["Internal business data"],"decision_impact":"Assists humans (advisory)","human_oversight_level":"All outputs reviewed by a human","vendor_maturity":"Mature (SOC 2 Type II, signed DPA, security certs)","business_unit":"Marketing"}'
```

## Google OAuth (browser)
- Login page "Continue with Google" → redirects to auth.emergentagent.com?redirect=<origin>/auth/callback
- Returns to {origin}/dashboard#session_id=... ; AppRouter detects session_id in hash, calls POST /api/auth/google/session
- For automated testing, create a session row directly:
```
mongosh --eval "
use('test_database');
var uid='user_test'+Date.now();
db.users.insertOne({user_id:uid,email:'qa'+Date.now()+'@example.com',name:'QA',role:'admin',org_id:'org_qa',auth_provider:'google',created_at:new Date().toISOString()});
db.organizations.insertOne({org_id:'org_qa',name:'QA Org',industry:'Financial Services',review_frequency_days:365,created_at:new Date().toISOString()});
var tok='test_session_'+Date.now();
db.user_sessions.insertOne({session_token:tok,user_id:uid,created_at:new Date(),expires_at:new Date(Date.now()+7*864e5)});
print(tok);"
```
Then use `Authorization: Bearer <tok>` or set cookie `session_token`.
