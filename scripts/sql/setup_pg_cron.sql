-- nestlio 예약 작업 트리거 설치 (Supabase 대시보드 › SQL Editor에서 실행, 다시 실행해도 안전).
--
-- DB가 10분마다 조건만 확인하고(앱은 깨우지 않음), 정해진 시각이거나 곧 나갈 일정 리마인더가 있을 때만
-- POST /internal/jobs/tick을 부른다. 어떤 작업이 밀렸는지는 앱이 정한다(app/scheduler/due.py).
-- 무조건 자주 부르지 않는 이유: Render 무료는 워크스페이스(growlio 포함)당 월 750시간이고, 넘으면 모두 멈춘다.
--
-- 실행 전: 아래 1번의 두 값을 채운다. **채운 파일을 커밋하지 않는다.**

-- 1. 주소·비밀값을 Vault에 저장 ---------------------------------------------------------------
create extension if not exists pg_cron;
create extension if not exists pg_net;

do $setup$
declare
  app_url text := '<백엔드 주소>';                  -- 예: https://nestlio.onrender.com (정적 프론트 주소가 아님)
  job_secret text := '<INTERNAL_JOB_SECRET>';      -- Render 백엔드 환경변수와 같은 값
  item record;
  existing uuid;
begin
  if app_url like '<%' or job_secret like '<%' then
    raise exception '백엔드 주소와 INTERNAL_JOB_SECRET을 먼저 채워 주세요';
  end if;
  for item in
    select * from (values ('nestlio_app_url', rtrim(app_url, '/')), ('nestlio_job_secret', job_secret)) as v(name, secret)
  loop
    select id into existing from vault.secrets where name = item.name;
    if existing is null then
      perform vault.create_secret(item.secret, item.name);
    else
      perform vault.update_secret(existing, item.secret);
    end if;
  end loop;
end
$setup$;

-- 2. 지금 앱을 깨워야 하나 ---------------------------------------------------------------------
-- scripts/check_migration_drift.py가 아래 표시 사이를 임베디드 Postgres에서 실행해 검증한다.
-- household.events 칸 이름을 바꾸면 이 함수도 고치고 Supabase에서 이 파일을 다시 실행한다.
-- [tick_due:begin]
create or replace function household.tick_due(p_now timestamp) returns boolean
language sql stable set search_path = '' as $fn$
  select
    -- 정해진 시각(KST): 반복거래 07:00 · 요약 08:00 · 순자산 08:05 · 안전망 20:00 뒤, 낮에 한 번 더.
    -- 첫 호출이 실패해도 되게 두 번씩 부른다(끝난 작업은 앱이 다시 돌리지 않는다).
    (extract(hour from p_now) in (7, 8, 13, 20) and extract(minute from p_now) between 10 and 29)
    or exists (
      select 1
      from household.events e
      cross join lateral (select make_interval(mins => e.reminder_minutes_before) as lead) l
      where e.reminder_minutes_before is not null
        and e.frequency = 'once'
        and e.completed_at is null
        and e.start_at > p_now
        and (
          (e.start_at - l.lead > p_now - interval '10 minutes' and e.start_at - l.lead <= p_now + interval '10 minutes')
          -- 리마인더 시각이 이미 지난 일정을 방금 만든 경우
          or (e.start_at - l.lead <= p_now and e.created_at > p_now - interval '10 minutes')
        )
    )
    or exists (
      select 1
      from household.events e
      cross join lateral (select make_interval(mins => e.reminder_minutes_before) as lead) l
      -- 리마인더가 지금 전후 10분인 회차가 있을 수 있는 날짜(자정을 걸치면 둘)
      cross join lateral (
        values ((p_now - interval '10 minutes' + l.lead)::date), ((p_now + interval '10 minutes' + l.lead)::date)
      ) d(day)
      cross join lateral (select d.day + e.start_at::time as start_at) o
      where e.reminder_minutes_before is not null
        and e.frequency <> 'once'
        and d.day >= e.start_at::date
        and (e.recurrence_end_date is null or d.day <= e.recurrence_end_date)
        -- 주기가 안 맞는 날은 거른다. 모르는 주기는 통과시킨다(헛부름은 해가 없고 빠뜨리면 리마인더가 안 간다).
        and (e.frequency <> 'weekly' or extract(dow from d.day) = extract(dow from e.start_at))
        and (
          e.frequency <> 'monthly'
          or extract(day from d.day) = least(
            extract(day from e.start_at),
            extract(day from date_trunc('month', d.day::timestamp) + interval '1 month - 1 day')
          )
        )
        and o.start_at > p_now
        and o.start_at - l.lead > p_now - interval '10 minutes'
        and o.start_at - l.lead <= p_now + interval '10 minutes'
    )
$fn$;
revoke all on function household.tick_due(timestamp) from public;
-- [tick_due:end]

-- 3. 10분마다 확인 (같은 이름이면 덮어쓴다) ---------------------------------------------------------
-- 잠든 앱이 깨어나길 기다리도록 타임아웃을 길게 준다(pg_net 기본값은 몇 초뿐).
select cron.schedule(
  'nestlio-tick',
  '*/10 * * * *',
  $job$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'nestlio_app_url') || '/internal/jobs/tick',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'X-Internal-Job-Secret', (select decrypted_secret from vault.decrypted_secrets where name = 'nestlio_job_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 170000
  )
  where household.tick_due((now() at time zone 'Asia/Seoul')::timestamp)
  $job$
);

-- 확인 ----------------------------------------------------------------------------------------
-- 확인 작업이 도는지(10분마다 한 줄, succeeded):
--   select start_time, status, return_message from cron.job_run_details
--   where jobid = (select jobid from cron.job where jobname = 'nestlio-tick') order by start_time desc limit 10;
-- 앱 응답(07:10 등 부른 뒤 status_code 200 — growlio도 pg_net을 쓰면 섞여 보인다. 몇 시간만 보관됨):
--   select created, status_code, timed_out, error_msg, left(content, 200) from net._http_response order by created desc limit 10;
