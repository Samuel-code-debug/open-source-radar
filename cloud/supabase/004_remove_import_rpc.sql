-- Run only AFTER import and row-count verification have completed.
begin;
drop function if exists public.radar_import(text,jsonb);
notify pgrst, 'reload schema';
commit;
