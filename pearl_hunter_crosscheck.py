"""Compare independent public chain observations, without authorizing mining."""
import math
from datetime import datetime


def number(value):
    if type(value) not in (int, float):
        raise ValueError('invalid number')
    if not math.isfinite(value) or value <= 0:
        raise ValueError('invalid number')
    return float(value)


def compare(pool, chain, now, received):
    result = dict(live=False, eligible=False, units_verified=False,
                  explorer_provider_freshness_verified=False, status='unavailable')
    try:
        if (type(now) is not int or type(received) is not int or not 0 <= now-received <= 120
                or pool['coin'] not in ('PRL','PEARL') or pool['network'] != 'mainnet'
                or pool['algorithm'] != 'pearlhash' or pool['unit'] != 'MAC/s'):
            return result
        stamp = datetime.fromisoformat(pool['updatedAt'].replace('Z','+00:00'))
        if stamp.tzinfo is None or not 0 <= now-stamp.timestamp() <= 120:
            return result
        p = pool['networkStats']
        ph, ch = p['height'], chain['blockHeight']
        if any(type(h) is not int or h <= 0 for h in (ph,ch)):
            return result
        pr, cr = number(p['hashrate']), number(chain['networkHashPs'])
        ratio = cr/pr
        if not math.isfinite(ratio):
            return result
        difficulty_ratio = None
        if ph == ch and 'difficulty' in p and 'difficulty' in chain:
            difficulty_ratio = number(chain['difficulty'])/number(p['difficulty'])
            if not math.isfinite(difficulty_ratio):
                return result
        agrees = abs(ph-ch)<=2 and .8<=ratio<=1.2 and (difficulty_ratio is None or .99<=difficulty_ratio<=1.01)
        return dict(result, status='numerically_close' if agrees else 'disagreement',
                    peryn_height=ph, explorer_height=ch, height_gap=abs(ph-ch),
                    explorer_to_peryn_rate_ratio=ratio, same_height_difficulty_ratio=difficulty_ratio,
                    peryn_age_seconds=round(now-stamp.timestamp(),3),
                    explorer_receipt_age_seconds=now-received)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return result
