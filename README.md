# Compta Niger (SYSCOHADA) — Kit de démarrage

Architecture prête pour **GitHub + Railway + Flutter** avec gestion stricte des rôles (`ADMIN`, `CHEF_COMPTABLE`, `SAISIE`, `LECTURE`), comptabilité en partie double en **XOF / FCFA** (entiers `BIGINT`) et journal d'audit.

## Structure
- `backend/` : API FastAPI + Dockerfile + configuration Railway + `init.sql` (schéma PostgreSQL + plan comptable SYSCOHADA Niger)
- `frontend_flutter/` : service Dart (`api_service.dart`) pour connecter votre app Flutter à l'API Railway
- `docker-compose.yml` : déploiement local/VPS alternatif

## Déploiement rapide sur Railway
1. Créez un projet **Railway** et ajoutez un service **PostgreSQL**.
2. Exécutez `backend/init.sql` sur votre base PostgreSQL Railway (via `psql` ou DBeaver).
3. Connectez votre dépôt **GitHub** à Railway en définissant `/backend` comme *Root Directory*.
4. Ajoutez les variables d'environnement dans Railway :
   - `DATABASE_URL` : `${{Postgres.DATABASE_URL}}`
   - `JWT_SECRET` : une longue chaîne aléatoire sécurisée
5. Déployez : Railway utilisera automatiquement `backend/Dockerfile` et exposera l'API en HTTPS.
