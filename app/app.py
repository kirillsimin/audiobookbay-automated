import os, re, requests
from flask import Flask, request, render_template, jsonify
from bs4 import BeautifulSoup
from qbittorrentapi import Client
from transmission_rpc import Client as transmissionrpc
from deluge_web_client import DelugeWebClient as delugewebclient
from dotenv import load_dotenv
from urllib.parse import urlparse, quote

app = Flask(__name__)

# Load environment variables
load_dotenv()

ABB_HOSTNAME = os.getenv("ABB_HOSTNAME", "audiobookbay.lu")
PAGE_LIMIT = int(os.getenv("PAGE_LIMIT", 5))
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", 15))
# Optional proxy for AudioBookBay requests only. Either give a full URL in ABB_PROXY,
# or the parts in ABB_PROXY_HOST/PORT/USER/PASS (no URL-encoding needed).
ABB_PROXY = os.getenv("ABB_PROXY")
ABB_PROXY_HOST = os.getenv("ABB_PROXY_HOST")
if not ABB_PROXY and ABB_PROXY_HOST:
    _scheme = os.getenv("ABB_PROXY_SCHEME", "socks5h")
    _port = os.getenv("ABB_PROXY_PORT", "1080")
    _user = os.getenv("ABB_PROXY_USER")
    _pass = os.getenv("ABB_PROXY_PASS", "")
    _auth = f"{quote(_user, safe='')}:{quote(_pass, safe='')}@" if _user else ""
    ABB_PROXY = f"{_scheme}://{_auth}{ABB_PROXY_HOST}:{_port}"
ABB_PROXIES = {"http": ABB_PROXY, "https": ABB_PROXY} if ABB_PROXY else None
DOWNLOAD_CLIENT = os.getenv("DOWNLOAD_CLIENT")
DL_URL = os.getenv("DL_URL")

if DL_URL:
    parsed_url = urlparse(DL_URL)
    DL_SCHEME = parsed_url.scheme
    DL_HOST = parsed_url.hostname
    DL_PORT = parsed_url.port
else:
    DL_SCHEME = os.getenv("DL_SCHEME", "http")
    DL_HOST = os.getenv("DL_HOST")
    DL_PORT = os.getenv("DL_PORT")
    if DL_HOST and DL_PORT:
        DL_URL = f"{DL_SCHEME}://{DL_HOST}:{DL_PORT}"

DL_USERNAME = os.getenv("DL_USERNAME")
DL_PASSWORD = os.getenv("DL_PASSWORD")
DL_CATEGORY = os.getenv("DL_CATEGORY", "Audiobookbay-Audiobooks")
SAVE_PATH_BASE = os.getenv("SAVE_PATH_BASE")
NAV_LINK_NAME = os.getenv("NAV_LINK_NAME")
NAV_LINK_URL = os.getenv("NAV_LINK_URL")

print(f"ABB_HOSTNAME: {ABB_HOSTNAME}")
print(f"ABB_PROXY: {urlparse(ABB_PROXY).hostname if ABB_PROXY else None}")
print(f"DOWNLOAD_CLIENT: {DOWNLOAD_CLIENT}")
print(f"DL_HOST: {DL_HOST}")
print(f"DL_PORT: {DL_PORT}")
print(f"DL_URL: {DL_URL}")
print(f"DL_USERNAME: {DL_USERNAME}")
print(f"DL_CATEGORY: {DL_CATEGORY}")
print(f"SAVE_PATH_BASE: {SAVE_PATH_BASE}")
print(f"NAV_LINK_NAME: {NAV_LINK_NAME}")
print(f"NAV_LINK_URL: {NAV_LINK_URL}")
print(f"PAGE_LIMIT: {PAGE_LIMIT}")

@app.context_processor
def inject_nav_link():
    return {
        'nav_link_name': NAV_LINK_NAME,
        'nav_link_url': NAV_LINK_URL
    }

def search_audiobookbay(query, max_pages=PAGE_LIMIT):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36'
    }
    results = []
    for page in range(1, max_pages + 1):
        url = f"https://{ABB_HOSTNAME}/page/{page}/?s={query.replace(' ', '+')}&cat=undefined%2Cundefined"
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT, proxies=ABB_PROXIES)
        if response.status_code != 200:
            print(f"[ERROR] Failed to fetch page {page}. Status Code: {response.status_code}")
            break

        soup = BeautifulSoup(response.text, 'html.parser')
        for post in soup.select('.post'):
            try:
                title_elem = post.select_one('.postTitle > h2 > a')
                title = title_elem.text.strip()
                link = f"https://{ABB_HOSTNAME}{title_elem['href']}"

                cover = post.select_one('img')['src'] if post.select_one('img') else "/static/images/default_cover.jpg"

                # Extract metadata text block
                meta_block = post.select_one('.postContent').text

                # Extract Posted date, Format/Bitrate, File Size
                posted = re.search(r"Posted:\s*(.+?)\s*Format:", meta_block)
                format_bitrate = re.search(r"Format:\s*(.*?)\s*/\s*Bitrate:\s*(.+?)\s*File Size:", meta_block)
                file_size = re.search(r"File Size:\s*(\d+(?:\.\d+)?)\s*(GBs|MBs)", meta_block)

                results.append({
                    'title': title,
                    'link': link,
                    'cover': cover,
                    'posted': posted.group(1).strip() if posted else 'Unknown',
                    'format': format_bitrate.group(1).strip() if format_bitrate else 'Unknown',
                    'bitrate': format_bitrate.group(2).strip() if format_bitrate else 'Unknown',
                    'file_size': f"{file_size.group(1).strip()} {file_size.group(2)}" if file_size else 'Unknown'
                })
            except Exception as e:
                print(f"[ERROR] Skipping post due to error: {e}")
                continue
    return results

def extract_magnet_link(details_url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36'
    }
    try:
        response = requests.get(details_url, headers=headers, timeout=REQUEST_TIMEOUT, proxies=ABB_PROXIES)
        if response.status_code != 200:
            print(f"[ERROR] Failed to fetch details page. Status Code: {response.status_code}")
            return None

        soup = BeautifulSoup(response.text, 'html.parser')

        info_hash_row = soup.find('td', string=re.compile(r'Info Hash', re.IGNORECASE))
        if not info_hash_row:
            print("[ERROR] Info Hash not found on the page.")
            return None
        info_hash = info_hash_row.find_next_sibling('td').text.strip()

        tracker_rows = soup.find_all('td', string=re.compile(r'http://', re.IGNORECASE))
        trackers = [row.text.strip() for row in tracker_rows]

        github_trackers = []
        try:
            print("[INFO] Fetching additional trackers from GitHub...")
            github_url = "https://raw.githubusercontent.com/ngosang/trackerslist/master/trackers_all_http.txt"
            tracker_response = requests.get(github_url, timeout=5)
            if tracker_response.status_code == 200:
                github_trackers = [t.strip() for t in tracker_response.text.splitlines() if t.strip()][:50]
                print(f"[INFO] Fetched {len(github_trackers)} GitHub trackers.")
            else:
                print(f"[WARN] Failed to fetch GitHub trackers: HTTP {tracker_response.status_code}")
        except Exception as e:
            print(f"[WARN] Exception during GitHub tracker fetch: {e}")


        combined_trackers = list(dict.fromkeys(trackers + github_trackers))[:30]
        trackers_query = "&".join(f"tr={requests.utils.quote(tracker)}" for tracker in combined_trackers)
        magnet_link = f"magnet:?xt=urn:btih:{info_hash}&{trackers_query}"

        print(f"[DEBUG] Generated Magnet Link: {magnet_link}")
        return magnet_link

    except Exception as e:
        print(f"[ERROR] Failed to extract magnet link: {e}")
        return None

def sanitize_title(title):
    return re.sub(r'[<>:"/\\|?*]', '', title).strip()

@app.route('/', methods=['GET', 'POST'])
def search():
    books = []
    query = ''
    try:
        if request.method == 'POST':
            query = request.form.get('query', '').strip()
            if query:
                books = search_audiobookbay(query.lower())
        return render_template('search.html', books=books, query=query)
    except Exception as e:
        print(f"[ERROR] Failed to search: {e}")
        return render_template('search.html', books=books, query=query, error=f"Failed to search. {str(e)}")

@app.route('/send', methods=['POST'])
def send():
    data = request.json
    details_url = data.get('link')
    title = data.get('title')
    if not details_url or not title:
        return jsonify({'message': 'Invalid request'}), 400

    try:
        magnet_link = extract_magnet_link(details_url)
        if not magnet_link:
            return jsonify({'message': 'Failed to extract magnet link'}), 500

        save_path = f"{SAVE_PATH_BASE}/{sanitize_title(title)}"

        if DOWNLOAD_CLIENT == 'qbittorrent':
            qb = Client(host=DL_HOST, port=DL_PORT, username=DL_USERNAME, password=DL_PASSWORD)
            # qb.auth_log_in()
            qb.torrents_add(urls=magnet_link, save_path=save_path, category=DL_CATEGORY)
        elif DOWNLOAD_CLIENT == 'transmission':
            transmission = transmissionrpc(host=DL_HOST, port=DL_PORT, protocol=DL_SCHEME, username=DL_USERNAME, password=DL_PASSWORD)
            transmission.add_torrent(magnet_link, download_dir=save_path)
        elif DOWNLOAD_CLIENT == "delugeweb":
            delugeweb = delugewebclient(url=DL_URL, password=DL_PASSWORD)
            delugeweb.login()
            delugeweb.add_torrent_magnet(magnet_link, save_directory=save_path, label=DL_CATEGORY)
        else:
            return jsonify({'message': 'Unsupported download client'}), 400

        return jsonify({'message': 'Download added successfully! This may take some time, the download will show in Audiobookshelf when completed.'})
    except Exception as e:
        return jsonify({'message': str(e)}), 500

@app.route('/status')
def status():
    try:
        if DOWNLOAD_CLIENT == 'transmission':
            transmission = transmissionrpc(host=DL_HOST, port=DL_PORT, username=DL_USERNAME, password=DL_PASSWORD)
            torrents = transmission.get_torrents()
            torrent_list = [
                {
                    'name': torrent.name,
                    'progress': round(torrent.progress, 2),
                    'state': torrent.status,
                    'size': f"{torrent.total_size / (1024 * 1024):.2f} MB"
                }
                for torrent in torrents
            ]
            return render_template('status.html', torrents=torrent_list)
        elif DOWNLOAD_CLIENT == 'qbittorrent':
            qb = Client(host=DL_HOST, port=DL_PORT, username=DL_USERNAME, password=DL_PASSWORD)
            # qb.auth_log_in()
            torrents = qb.torrents_info(category=DL_CATEGORY)
            torrent_list = [
                {
                    'name': torrent.name,
                    'progress': round(torrent.progress * 100, 2),
                    'state': torrent.state,
                    'size': f"{torrent.total_size / (1024 * 1024):.2f} MB"
                }
                for torrent in torrents
            ]
        elif DOWNLOAD_CLIENT == "delugeweb":
            delugeweb = delugewebclient(url=DL_URL, password=DL_PASSWORD)
            delugeweb.login()
            torrents = delugeweb.get_torrents_status(
                filter_dict={"label": DL_CATEGORY},
                keys=["name", "state", "progress", "total_size"],
            )
            torrent_list = [
                {
                    "name": torrent["name"],
                    "progress": round(torrent["progress"], 2),
                    "state": torrent["state"],
                    "size": f"{torrent['total_size'] / (1024 * 1024):.2f} MB",
                }
                for k, torrent in torrents.result.items()
            ]
        else:
            return jsonify({'message': 'Unsupported download client'}), 400
        return render_template('status.html', torrents=torrent_list)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'message': f"Failed to fetch torrent status: {e}"}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5078)
