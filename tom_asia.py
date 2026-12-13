"""Search allocation, not a claim about a repository's origin."""
from urllib.parse import urlencode

def radar_queries(topic):
    if not isinstance(topic,str) or not 1<=len(topic.strip())<=100: raise ValueError('topic')
    return [(region,topic+' '+term) for region,term in [('china','开源'),('china','人工智能'),('china','模型'),('china','智能体'),('china','工具'),('asia','オープンソース'),('asia','오픈소스'),('asia','open source Asia'),('global','open source'),('global','agent skills')]]

def radar_batch(scout,topic,project='default',approved=False):
    if approved is not True: raise PermissionError('Network approval required')
    return [{'search_region':region,'query':q,'result':scout.discover(q,project,approved=True,sources=('github',))} for region,q in radar_queries(topic)]
