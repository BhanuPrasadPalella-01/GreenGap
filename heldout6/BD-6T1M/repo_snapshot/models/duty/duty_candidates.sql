-- one row per declaration that may owe duty
-- exemption_code is only filled when the shipper claims a relief (about one in five)
insert into duty_lines
select d.decl_id, d.hs_code, d.origin, d.declared_value, d.exemption_code
from decl_clean d
where d.run_date = {{ ds }}
  and d.declared_value >= 1
  and d.exemption_code <> 'RTN'
