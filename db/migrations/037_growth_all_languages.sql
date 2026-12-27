-- 037: scripts and free guides in every Growth Studio language (owner, 27 Dec 2026). Migrations 025 and 026 allowed only
-- 'en', 'hi' and 'hinglish', so a script written in Marathi (or any of the 13 languages added on 25 Dec 2026) was lost
-- when saving and the app showed "Something went wrong". The list of languages lives in one place,
-- app/growth/languages.py (the server refuses any other); the database checks only the shape of the code.
alter table growth_scripts drop constraint if exists growth_scripts_language_check;
alter table growth_scripts add constraint growth_scripts_language_check check (language ~ '^[a-z]{2,8}$');
alter table growth_handouts drop constraint if exists growth_handouts_language_check;
alter table growth_handouts add constraint growth_handouts_language_check check (language ~ '^[a-z]{2,8}$');
