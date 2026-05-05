import json
import tldextract
def import_har_json(path):
    '''
    path: string, path to HAR or JSON file
    Import HAR or JSON file and return its content as a dictionary.
    Return a dictionary.
    '''
    with open(resolve_path(path), 'r', encoding='utf-8') as f:
        har_data = json.load(f)
        return har_data

def get_nested_value(data, key_path):
    '''
    data: dictionary
    key_path: string, comma-space-separated keys, e.g. 'response, redirectURL'
    Retrieve a nested value from a dictionary using a comma-space-separated key path.
    Return the value if found, otherwise None.
    '''
    key_path = key_path.split(', ')
    for key in key_path:
        data = data.get(key)
    return data

def eTLD_plus_one(url):
    '''
    url: string, expected to be a valid URL
    Return the eTLD+1 as a string.
    '''
    parsed_url = tldextract.extract(url)
    if parsed_url.domain and parsed_url.suffix:
        return f"{parsed_url.domain}.{parsed_url.suffix}"


def third_party_domains(har_data):
    """
    har_data: dictionary, content of a HAR file
    Identify third-party domains contacted during the page load.
    Return: a tuple containing
        - the count of third-party requests.
        - a list of distinct third-party domains.
    """
    # Create a list of all contacted domains
    contacted_domains = []
    third_party_requests = 0

    # Exclude the main domain (the domain of the first request)
    main_domain = eTLD_plus_one(har_data["log"]["pages"][0]["title"])

    for entry in har_data["log"]["entries"]:
        if entry["response"] and (
            get_nested_value(entry, "response, headers") 
            or 
            get_nested_value(entry, "response, content")
            ):
            url = entry["request"]["url"]
            domain = eTLD_plus_one(url)
            if domain != main_domain:
                contacted_domains.append(domain)
                third_party_requests += 1

    # Remove duplicates
    contacted_domains = list(set(contacted_domains))

    return third_party_requests, contacted_domains

def count_log_entries_key(log_entries, key_path):
    '''
    log_entries: dictionary
    key_path: string, comma-space-separated keys, e.g. 'response, redirectURL'
    Count log entries that contain a specific (nested) key.
    Return 
    - the count
    - a list of the corresponding entries.
    '''
    entries = []

    for entry in log_entries:
        # If the value of the nested key is not None, add it to the list
        if get_nested_value(entry, key_path):
            entries.append(get_nested_value(entry, key_path))
    return len(entries), entries

# ================================== Other Analysis Functions ================================== #
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent

def resolve_path(p: str) -> Path:
    p = Path(p)
    return p if p.is_absolute() else (BASE_DIR / p)

def get_category_specific_domains(category):
    """
    Given a category, return all entity URLs in that category.
    A single entity may have more than one domain.
    """

    disconnect_services = import_har_json("../lists/services.json")

    # Check if the category exists
    if category not in disconnect_services["categories"]:
        print("The category you entered does not exist. It is case sensitive.")
        exit(1)

    services_domains = []

    # Loop through each service entry in the category
    for entry in disconnect_services["categories"][category]:
        # Each entry is a dict with one service name
        for service_name, service_data in entry.items():
            # service_data maps URL -> domain list
            for _, domains in service_data.items():
                for domain in domains:
                    services_domains.append(domain)

    return services_domains


def get_domains_from_category(third_party_domains, category):
    """
    Given a list of third-party domains and a category,
    return those in the list of third-party domains that belong to that category.
    """
    domains_spotted = []
    domains_in_category = get_category_specific_domains(category)

    for third_party_domain in third_party_domains:
        if third_party_domain in domains_in_category:
            domains_spotted.append(third_party_domain)

    return domains_spotted


def get_distinct_entities(third_party_domains, entity_list):
    """
    Map third-party domains to entities using the Disconnect list.
    Return a count and list of unique entities.
    Optionally, you can get the entities of specific domain.
    """
    entities = set()
    unknown = set()

    # Check if the third_party_domains spotted are in the Disconnect list
    for domain in third_party_domains:
        if domain in entity_list:
            entities.add(entity_list[domain])
        else:
            # Unknown
            unknown.add(domain)
    return len(entities), list(entities), list(unknown)


def remove_file_type(harfile):
    return harfile[:-4]


def add_country_to_harfile(harfile, site_list):
    har_domain = remove_file_type(harfile["name"])

    for domain, country in zip(
        site_list["domain"].tolist(), site_list["country"].tolist()
    ):
        if har_domain == domain:
            harfile["country"] = {}
            harfile["country"] = country
    return harfile


def add_country_harfile_list(harfiles, site_list):
    for hfile in harfiles:
        add_country_to_harfile(hfile, site_list)


def is_european_country(har_file, european_tlds):
    """
    Return True if the har_file has european TLD
    """
    return any([har_file["country"] == eu_tld for eu_tld in european_tlds])


def is_us(har_file):
    """
    Return TRUE if the har_file TLD is "us"
    """
    return har_file["country"] == "us"


def assign_bucket(hfile, european_tlds):
    if is_european_country(hfile, european_tlds):
        return "eu"
    if is_us(hfile):
        return "us"
    return None


# Returns the country of a website based on site-list.csv
def get_country(domain, site_list):
    return site_list.loc[site_list["domain"] == domain, "country"].iloc[0]


# Checks if an entry has a response and if the response is non-empty
def has_valid_response(entry):
    for key in entry.keys():
        if key=="response": # response exists
            if entry[key]["headers"]: # response has headers
                if entry[key]["content"]["size"]!=0: # response has content
                    return True
    return False

# Returns a list of categories and the domains listed under them from Disconnect's blocklist
def get_disconnect_category_domains():
    category_domains = {}
    disconnect_services = import_har_json("../lists/services.json")
    
    for category, entities in disconnect_services["categories"].items(): 
        domains = []
        for entity in entities:
            for content in entity.values():
                for entity_domains in content.values():
                    domains.extend(entity_domains)
        category_domains[category] = domains
        
    return category_domains

# Returns all the domain's categories, based on Disconnect's blocklist
def get_domain_categories(domain):
    categories = []
    disconnect_category_domains = get_disconnect_category_domains()
    
    for category in disconnect_category_domains:
        if domain in disconnect_category_domains[category]:
            categories.append(category)
    return categories