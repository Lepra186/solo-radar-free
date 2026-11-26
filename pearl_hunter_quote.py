"""Read-only Peryn PPS+ indicative quote, never verified wallet revenue.
Schema: https://docs.peryn.ai/ section 10. No currency or hashrate guessing.
"""
from decimal import Decimal, InvalidOperation
from datetime import datetime


def decimal_positive(value):
    if type(value) not in (str, int, float, Decimal):
        raise ValueError('invalid number')
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('invalid number') from exc
    if not number.is_finite() or number <= 0:
        raise ValueError('invalid number')
    return number


def peryn_pps_quote(data, now, rig_macs):
    if (type(now) is not int or type(data.get('v')) is not int or data['v'] != 1
            or data.get('coin') not in ('PRL', 'PEARL')
            or data.get('network') != 'mainnet'
            or data.get('algorithm') != 'pearlhash' or data.get('unit') != 'MAC/s'):
        raise ValueError('unexpected quote schema')
    stamp = datetime.fromisoformat(data['updatedAt'].replace('Z', '+00:00'))
    if stamp.tzinfo is None or not 0 <= now-stamp.timestamp() <= 120:
        raise ValueError('stale or future quote')
    scheme = data['fees']['fpps']
    if scheme.get('open') is not True:
        raise ValueError('PPS+ unavailable')
    rate = decimal_positive(scheme['prlPerPhDay'])
    power = decimal_positive(rig_macs)
    return {'source': 'Peryn', 'scheme': 'PPS+', 'currency': 'PRL',
            'unit': 'MAC/s', 'provider_timestamp': int(stamp.timestamp()),
            'net_prl_per_ph_day': str(rate),
            'estimated_net_prl_per_day': str(rate * power / Decimal('1e15')),
            'verified_revenue': False, 'budget_eligible': False, 'live': False}
