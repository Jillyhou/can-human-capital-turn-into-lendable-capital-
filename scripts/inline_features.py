"""
Inline feature builder using panel + standalone source modules.
No import of src/features/filing_sentiment.py to avoid stale path resolution.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
sys.path.insert(0, str(ROOT / 'src'))

from features.filing_sentiment import filing_sentiment

panel = pd.read_parquet(ROOT / 'data/interim/pilot_panel.parquet')
print('Panel rows:', panel.shape[0])

# Inline call to avoid stale module load
sent = filing_sentiment(panel, ROOT)
print('Sentiment rows:', sent.shape[0], 'nonzero:', int(sent['filing_sentiment_count'].gt(0).sum()))
print('Sample sentiment:')
print(sent[sent['filing_sentiment_count'].gt(0)].head(20).to_string(index=False))
