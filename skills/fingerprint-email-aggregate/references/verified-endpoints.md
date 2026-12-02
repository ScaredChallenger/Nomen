# Verified Endpoints — Email Aggregate (Option A)

Every source included in `fingerprint/checkers/email.py` with its verified endpoint, auth requirement, and response shape. Use this as the reference when wiring `.env` tokens or verifying stub behavior.

| Source | Endpoint | Auth | Returns email identity? | Verified response fields |
|---|---|---|---|---|
| Gravatar | `https://www.gravatar.com/avatar/{md5}?d=404&s=200` | None (free) | Yes (hash = identity) | `exists`, `avatar_url`, `email_confirmed` |
| Have I Been Pwned | `https://haveibeenpwned.com/api/v3/breachedaccount/{email}` | Token (`hibp-api` header) | Implicit (query = email) | `Name`, `Title`, `Domain`, `BreachDate`, `DataClasses`, `PwnCount` |
| Dehashed | `https://api.dehashed.com/search?query=email:{email}` | Token (`X-API-Token`) | Yes (breach records include email field) | `email`, `username`, `name`, `database_name`, `date` |
| Clearbit | `POST https://person.clearbit.com/v2/combined/find` | Token (`Authorization: Bearer`) | Yes (`person.email.value`) | `person.email.value`, `person.name.fullName`, `employment.name`, `social.twitter.handle` |
| Gmail / Google People | `GET https://people.googleapis.com/v1/people/me` | OAuth (`userinfo.profile` + `userinfo.email`) | Only auth'd user (not arbitrary lookup) | `names[].displayName`, `emailAddresses[].value`, `photos[].url` |
| Grammarly License | `GET https://api.grammarly.com/ecosystem/api/v1/users` | OAuth (`users-api:read`) | Only institution members (not arbitrary lookup) | `data[].email`, `data[].name`, `data[].last_activity_at`, `data[].is_admin` |
| Domain (from email) | `https://{domain}` (HTTP HEAD) + DNS | None (public) | Partial (domain = identity; mailbox = unverified) | `exists`, `status_code`, `domain_registered` |

Excluded (documented, not hidden) — 18 social platforms whose public APIs take username/handle and return profile, not email identity: `github`, `twitter`, `instagram`, `linkedin`, `tiktok`, `reddit`, `bluesky`, `youtube`, `twitch`, `steam`, `medium`, `devto`, `behance`, `dribbble`, `artstation`, `deviantart`, `substack`, `hashnode`, `goodreads`.
