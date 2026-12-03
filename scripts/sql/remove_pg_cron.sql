-- setup_pg_cron.sql이 만든 것만 지운다. 확장(pg_cron·pg_net)은 같은 DB의 다른 앱이 쓸 수 있어 남긴다.
select cron.unschedule('nestlio-tick');
drop function if exists household.tick_due(timestamp);
delete from vault.secrets where name in ('nestlio_app_url', 'nestlio_job_secret');
