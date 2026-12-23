# 统一股票代码配置
# 所有服务模块从此处导入股票代码配置，确保一致性

# 期货代码映射（使用 yfinance 可用的代码）
FUTURES_CODES = {
    # 黄金
    'AU0': {'name': '沪金主连', 'yf_code': 'GC=F'},
    'GC=F': {'name': 'COMEX黄金', 'yf_code': 'GC=F'},
    'GLD': {'name': '黄金ETF', 'yf_code': 'GLD'},
    # 白银
    'AG0': {'name': '沪银主连', 'yf_code': 'SI=F'},
    'SI=F': {'name': 'COMEX白银', 'yf_code': 'SI=F'},
    'SLV': {'name': '白银ETF', 'yf_code': 'SLV'},
    # 铜
    'CU0': {'name': '沪铜主连', 'yf_code': 'HG=F'},
    'HG=F': {'name': 'COMEX铜', 'yf_code': 'HG=F'},
    'HG0': {'name': '纽铜主连', 'yf_code': 'HG=F'},
    'LME_CU': {'name': '伦铜主连', 'yf_code': 'COPA.L'},
    'CPER': {'name': '铜ETF', 'yf_code': 'CPER'},
    # 铝
    'AL0': {'name': '沪铝主连', 'yf_code': 'ALI=F'},
    'ALI=F': {'name': 'COMEX铝', 'yf_code': 'ALI=F'},
    # 有色
    '159652.SZ': {'name': '有色50ETF', 'yf_code': '159652.SZ'},
}

# 指数代码映射
INDEX_CODES = {
    '000001.SS': {'name': '上证指数', 'yf_code': '000001.SS'},
    '399001.SZ': {'name': '深证成指', 'yf_code': '399001.SZ'},
    '399006.SZ': {'name': '创业板指', 'yf_code': '399006.SZ', 'etf_code': '159915.SZ'},
    '000300.SS': {'name': '沪深300', 'yf_code': '000300.SS'},
    '^GSPC': {'name': '标普500', 'yf_code': '^GSPC'},
    '000016.SS': {'name': '上证50', 'yf_code': '000016.SS', 'etf_code': '510050.SS'},
    '2800.HK': {'name': '恒生科技', 'yf_code': '2800.HK'},
    '^NDX': {'name': '纳指100', 'yf_code': '^NDX'},
}

# 分类代码映射（仅期货/指数/ETF，股票从数据库获取）
CATEGORY_CODES = {
    'heavy_metals': ['GC=F', 'HG=F', 'ALI=F', 'SI=F'],
    'gold': ['GLD', 'AU0'],
    'copper': ['HG0', 'LME_CU', 'CU0'],
    'aluminum': ['AL0'],
    'silver': ['SLV', 'AG0'],
    'index': ['000001.SS', '399001.SZ', '399006.SZ', '000300.SS', '^GSPC', '000016.SS', '2800.HK', '^NDX'],
    'cpu': ['AMD', 'INTC'],
}

# 分类名称映射
CATEGORY_NAMES = {
    'heavy_metals': '重金属',
    'gold': '黄金',
    'copper': '铜',
    'aluminum': '铝',
    'silver': '银',
    'index': '指数',
    'etf': 'ETF',
    'storage': '存储',
    'pcb': 'PCB',
    'cpu': 'CPU',
    'positions': '持仓',
    'custom': '自定义'
}

# 盯盘助手预置基准标的
BENCHMARK_CODES = [
    {'code': 'CL=F', 'name': 'WTI原油期货（美元/桶）', 'market': 'US'},
    {'code': 'BZ=F', 'name': '布伦特原油期货（美元/桶）', 'market': 'US'},
    {'code': 'GC=F', 'name': 'COMEX黄金', 'market': 'US'},
    {'code': 'SI=F', 'name': 'COMEX白银', 'market': 'US'},
    {'code': '^NDX', 'name': '纳指100', 'market': 'US'},
]

# 盯盘各市场分区的指数条（仅行情参照，不进 WATCH_CODES/告警/信号）
MARKET_INDICES = {
    'A': [
        {'code': '000001.SS', 'name': '上证'},
        {'code': '399006.SZ', 'name': '创业板'},
        {'code': '000688.SS', 'name': '科创50'},
    ],
    'KR': [
        {'code': '^KS11', 'name': 'KOSPI'},
    ],
}

# 盯盘股票池（唯一权威源，替代 watch_list 表）
WATCH_CODES = [
    {'code': '300489',    'name': '光智科技',  'market': 'A'},
    {'code': '688498',    'name': '源杰科技',  'market': 'A'},
    {'code': '002463',    'name': '沪电股份',  'market': 'A'},
    {'code': '300223',    'name': '君正股份',  'market': 'A'},
    {'code': '603986',    'name': '兆易创新',  'market': 'A'},
    {'code': '688766',    'name': '普冉股份',  'market': 'A'},
    {'code': '000660.KS', 'name': 'SK海力士',  'market': 'KR'},
    {'code': '2631.HK',   'name': '天岳先进',  'market': 'HK',
     'ah': {'code': '688234', 'market': 'A', 'name': '天岳先进'}},
    {'code': '2577.HK',   'name': '英诺赛科',  'market': 'HK'},
    {'code': '1810.HK',   'name': '小米集团',  'market': 'HK'},
    {'code': '0700.HK',   'name': '腾讯控股',  'market': 'HK'},
    {'code': '0358.HK',   'name': '江西铜业',  'market': 'HK',
     'ah': {'code': '600362', 'market': 'A', 'name': '江西铜业'}},
    {'code': '2476.HK',   'name': '胜宏科技',  'market': 'HK',
     'ah': {'code': '300476', 'market': 'A', 'name': '胜宏科技'}},
    {'code': '9992.HK',   'name': '泡泡玛特',  'market': 'HK'},
    {'code': '1888.HK',   'name': '建滔积层板', 'market': 'HK'},
    {'code': '9868.HK',   'name': '小鹏集团-W', 'market': 'HK'},
    {'code': '9618.HK',   'name': '京东集团-SW', 'market': 'HK'},
    {'code': '002156',    'name': '通富微电',  'market': 'A'},
    {'code': '600988',    'name': '赤峰黄金',  'market': 'A'},
    {'code': '000725',    'name': '京东方A',   'market': 'A'},
    {'code': '600584',    'name': '长电科技',  'market': 'A'},
    {'code': '688825',    'name': '长鑫存储',  'market': 'A'},
    {'code': '688041',    'name': '海光信息',  'market': 'A'},
    {'code': '0981.HK',   'name': '中芯国际',  'market': 'HK',
     'ah': {'code': '688981', 'market': 'A', 'name': '中芯国际'}},
    {'code': '1347.HK',   'name': '华虹宏力',  'market': 'HK',
     'ah': {'code': '688347', 'market': 'A', 'name': '华虹公司'}},
    {'code': '0100.HK',   'name': 'MiniMax',   'market': 'HK'},
    {'code': '2513.HK',   'name': '智谱',      'market': 'HK'},
    {'code': '688158',    'name': '优刻得-W',  'market': 'A'},
    {'code': '0763.HK',   'name': '中兴通讯',  'market': 'HK',
     'ah': {'code': '000063', 'market': 'A', 'name': '中兴通讯'}},
    {'code': '6951.HK',   'name': '三环集团',  'market': 'HK',
     'ah': {'code': '300408', 'market': 'A', 'name': '三环集团'}},
    {'code': '2899.HK',   'name': '紫金矿业',  'market': 'HK',
     'ah': {'code': '601899', 'market': 'A', 'name': '紫金矿业'}},
    {'code': '002428',    'name': '云南锗业',  'market': 'A'},
    {'code': 'NVDA',      'name': '英伟达',    'market': 'US'},
    {'code': 'AMD',       'name': 'AMD',       'market': 'US'},
    {'code': 'ANT',       'name': 'Anthropic', 'market': 'US'},
    {'code': 'XPEV',      'name': '小鹏ADR',   'market': 'US'},
    {'code': 'LITE',      'name': 'Lumentum',  'market': 'US'},
    {'code': 'WOLF',      'name': 'Wolfspeed', 'market': 'US'},
    {'code': 'SOXX',      'name': '半导体ETF', 'market': 'US'},
]
