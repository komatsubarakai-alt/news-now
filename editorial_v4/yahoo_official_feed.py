"""Use Yahoo's publisher-specific official RSS and its own article as the source."""
from datetime import datetime,timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
import json,re
from source_first import clean,headline,time_of,checked_url,YAHOO
D=Path(__file__).with_name('yahoo-direct-20261211')
def listing(xml,feed_url):
    p=urlsplit(feed_url)
    if p.scheme!='https' or p.netloc!=YAHOO or p.query or p.fragment or not re.fullmatch(r'/rss/media/[a-z0-9]+/all\.xml',p.path):raise ValueError('not a verified official publisher feed')
    if len(xml)>500_000 or b'\0' in xml or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():raise ValueError('unsafe RSS payload')
    ch=ET.fromstring(xml).find('channel')
    publisher=clean(ch.findtext('title')).removesuffix(' - Yahoo!ニュース')
    if not publisher or publisher.casefold() in {'yahoo!ニュース','yahoo','yahoo!'}:raise ValueError('no credited organization')
    rows=[]
    for item in ch.findall('item'):
        href=item.findtext('link') or '';u=urlsplit(href)
        # The source never follows feed-provided tracking strings to other hosts.
        if u.scheme!='https' or u.netloc!=YAHOO:continue
        href='https://'+YAHOO+u.path
        date=time_of(item.findtext('pubDate')); title=headline(item.findtext('title'))
        updated=time_of(item.findtext('updated') or item.findtext('{http://www.w3.org/2005/Atom}updated') or item.findtext('{http://purl.org/dc/terms/}modified'))
        if date and title and checked_url(href):rows.append({'url':href,'title':title,'date':date.isoformat(),'publisher':publisher,'summary':clean(item.findtext('description')),'updated':updated.isoformat() if updated else ''})
    return rows
