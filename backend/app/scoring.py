from datetime import datetime, timezone, date
import re

CATEGORIES = {
 '开发者工具': ['cli','debugging','git','developer-tools','api','code-analysis'],
 '自动化工具': ['automation','workflow','browser-automation','scheduler','scripting'],
 'AI 效率工具': ['llm','agent','ai','local-ai','machine-learning'],
 '生产力工具': ['productivity','notes','knowledge-management','clipboard','file-manager'],
 '自托管与基础设施': ['self-hosted','docker','monitoring','backup','sync'],
 '数据采集与处理': ['scraping','crawler','rss','data','visualization','aggregation'],
}
WEIGHTS = {'功能价值':25, '成长趋势':20, '维护活跃':20, '技术创新':15, '文档易用':10, '社区参与':10}
def age(value):
    if not value: return None
    return max(0, (datetime.now(timezone.utc)-datetime.fromisoformat(value.replace('Z','+00:00'))).days)
def classify(data):
    # Match whole tokens, not substrings: 'ai' must not fire on 'available'
    # and 'git' must not fire on 'digital'. Topics are matched case-insensitively.
    tokens = {t.lower() for t in data.get('topics', [])}
    tokens.update(re.findall(r'[a-z0-9][a-z0-9-]*', (data.get('description') or '').lower()))
    return max(CATEGORIES, key=lambda c: sum(t in tokens for t in CATEGORIES[c]))
def trend(snapshots, days=7):
    if len(snapshots)<2: return None
    end=snapshots[-1]; end_day=date.fromisoformat(end['day'])
    candidates=[s for s in snapshots if (end_day-date.fromisoformat(s['day'])).days>=days]
    if not candidates: return None
    start=candidates[-1]; span=(end_day-date.fromisoformat(start['day'])).days
    if span>days+2: return None
    delta=end['stars']-start['stars']
    return {'delta':delta, 'percent':round(delta/max(start['stars'],20)*100,2), 'days':span}
def score(data, readme, snapshots, weights=None):
    weights=weights or WEIGHTS
    text=readme.lower(); pushed=age(data.get('pushed_at')); growth=trend(snapshots)
    install=any(w in text for w in ['install','安装','getting started'])
    examples=any(w in text for w in ['usage','example','使用','示例'])
    dims={
      '功能价值': (min(100, 30*install+35*examples+20*bool(data.get('license'))+15*bool(data.get('description'))), '代理指标：安装说明、使用示例、许可证和项目简介；未实际验证功能'),
      '成长趋势': (min(100,max(0,50+growth['percent']*2)) if growth else None, '实际快照的 7 天净增长；低基数分母至少为 20' if growth else '不足 7 天可比快照，暂不计分'),
      '维护活跃': (max(0,100-(pushed or 0)*1.1) if pushed is not None and not data.get('archived') else 0, f'距最近代码推送 {pushed} 天；归档项目为 0 分'),
      '技术创新': (None, '规则无法可靠判断创新性，等待人工或 AI 分析'),
      '文档易用': (min(100,40*install+40*examples+20*(len(readme)>2000)), '安装说明、示例与 README 内容长度，属于代理指标'),
      '社区参与': (min(100, data.get('forks_count',0)*2+data.get('subscribers_count',0)*3), 'Fork 与真实 Watch 数量的有上限代理指标'),
    }
    covered=sum(weights[k] for k,(v,_) in dims.items() if v is not None)
    return {'total': round(sum(weights[k]*v for k,(v,_) in dims.items() if v is not None)/covered,1) if covered else None,
      'coverage':covered, 'version':'rules-v1', 'dimensions':[{'name':k,'score':round(v,1) if v is not None else None,'weight':weights[k],'reason':r} for k,(v,r) in dims.items()]}
