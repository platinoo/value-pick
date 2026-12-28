"""python3 trains/test_fares.py"""
from fares import rule, passes
R = lambda a, b='', i=(), e=(): rule((a, b or a), i, e)
assert R('ANY PERMITTED')[:2] == (None, frozenset())
assert R('LNER ONLY')[0] == {'GR'} and R('LNER & CONNECTNS')[0] == {'GR'}
assert R('AP NORTHERN ONLY')[0] == {'NT'} and R('AP GN & TL', 'AP GREAT NORTHERN & THAMESLINK')[0] == {'GN', 'TL'}
assert R('AP LUMO & SCOTRL', 'AP LUMO & SCOTRAIL')[0] == {'LD', 'SR'} and R('AP LUMO ST& SR', 'AP LUMO STIRL & SR')[0] == {'LF', 'SR'}
assert R('NOT GATWICK EXP', 'NOT VALID BY GATWICK EXPRESS')[1] == {'GX'}
assert R('NOT VALID ON HS1', 'NOT VALID ON SOUTHEASTERN HIGH SPEED SERVICES')[4] and not R('PLUS HIGH SPEED', 'VALID ON SOUTHEASTERN HIGH SPEED')[4]
assert R('VIA CHESTERFIELD', i={'CHD'})[2] == {'CHD'} and R('VIA HULL', i={'HUL'})[0] is None
assert R('GWR FIRSTUPGRADE') is None and R('SOMETHING NEW') is None
S = lambda *x: [frozenset(y.split()) for y in x]
assert passes('CHD', S('SHF CHD LEI STP', 'SHF LEI STP')) and not passes('LDS', S('NCL LDS SHF', 'NCL DON SHF')) and not passes('CHD', S('A B'))
print('ok')
