import datetime as dt, json, tempfile
from build import build, save
T = lambda t, c, n, d='': json.dumps({'TiplocV1': {'tiploc_code': t, 'crs_code': c, 'nalco': n, 'tps_description': d}}, separators=(',', ':'))
def S(uid, stp, a, b, runs, locs=None, st='P', cat='OO'):
    seg = {'CIF_train_category': cat, 'schedule_location': [{'tiploc_code': t, 'public_arrival': x, 'public_departure': y, 'platform': '1'} for t, x, y in locs or []]}
    return json.dumps({'JsonScheduleV1': {'CIF_train_uid': uid, 'CIF_stp_indicator': stp, 'schedule_start_date': a, 'schedule_end_date': b, 'schedule_days_runs': runs, 'atoc_code': 'GR', 'train_status': st, 'schedule_segment': seg}}, separators=(',', ':'))
base = dt.date(2026, 12, 28)  # a Monday
L = [('A', None, '2330'), ('B', '2355', '0005'), ('C2', '0030', None)]
lines = [T('A', 'AAA', '100000'), T('B', 'BBB', '200000'), T('C', 'CCC', '300000'), T('C2', 'XCC', '300004'), T('BUS', 'XBU', '300003', 'C BUS'),
         S('1', 'P', '2026-01-01', '2027-12-31', '1111100', L), S('1', 'C', '2026-12-30', '2026-12-30', '0010000'),
         S('1', 'O', '2026-12-31', '2026-12-31', '0001000', [('A', None, '2200'), ('C', '2300', None)]),
         S('2', 'P', '2026-01-01', '2027-12-31', '1111111', L, cat='EE'), S('3', 'P', '2026-01-01', '2026-02-01', '1111111', L), S('4', 'P', '2026-01-01', '2027-12-31', '1111111', L, st='F')]
r = build(lines, {'AAA': 1, 'BBB': 1, 'CCC': 1}, base)
assert len(r) == 2, r
main, one = [t for t in r if len(t[0]) == 3][0], [t for t in r if len(t[0]) == 2][0]
assert main[0] == [['AAA', None, 1410, '1'], ['BBB', 1435, 1445, '1'], ['CCC', 1470, None, '1']], main
assert [main[3] >> i & 1 for i in range(8)] == [1, 1, 0, 0, 1, 0, 0, 1] and one[3] == 8
with tempfile.TemporaryDirectory() as d:
    assert set(save(r, base, 0, d)) == {'AAA', 'BBB', 'CCC'}
print('timetable builder: all checks passed')
