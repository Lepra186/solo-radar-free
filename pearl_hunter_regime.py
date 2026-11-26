"""Explicit fork boundary for advisory history. Never authorizes mining."""
import json
import re
from pathlib import Path


def history_path(root, account, regime='legacy'):
    if not re.fullmatch(r'[0-9a-f]{64}', account):
        raise ValueError('invalid account key')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}', regime):
        raise ValueError('invalid regime')
    suffix = '' if regime == 'legacy' else '-' + regime
    return Path(root) / ('strategy-' + account + suffix + '.sqlite3')


def history_gate(root, network, now):
    """No inferred fork height; configured boundary stops legacy history.

    A future accepted adapter must explicitly select a new regime and use a
    separate network-point history as well. Missing config preserves legacy
    shadow collection, but cannot establish that the algorithm is unchanged.
    """
    path = Path(root) / 'fork-boundary.json'
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return 'legacy', 'fork_height_not_configured'
    except OSError:
        return None, 'fork_config_invalid'
    try:
        if len(raw) > 4096:
            raise ValueError('oversized config')
        cfg = json.loads(raw)
        if (not isinstance(cfg, dict) or set(cfg) != {'activation_height'}
                or type(cfg['activation_height']) is not int or cfg['activation_height'] <= 0):
            raise ValueError('invalid boundary')
        if network.get('live') is not False or type(now) is not int:
            return None, 'fork_height_unconfirmed'
        points = [p for p in network['sources'] if p.get('source') == 'Peryn'
                  and p.get('unit') == 'MAC/s' and p.get('status') == 'validated_point']
        if len(points) != 1:
            return None, 'fork_height_unconfirmed'
        p = points[0]
        h, t = p['height'], p['provider_timestamp']
        if type(h) is not int or h <= 0 or type(t) is not int or not 0 <= now-t <= 120:
            return None, 'fork_height_unconfirmed'
        if h >= cfg['activation_height']:
            return None, 'fork_adapter_not_accepted'
        return 'legacy', 'before_configured_fork'
    except (ValueError, TypeError, KeyError, AttributeError):
        return None, 'fork_config_or_observation_invalid'
