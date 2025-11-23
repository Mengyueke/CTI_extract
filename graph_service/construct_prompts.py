class sys_prompts:
    ab_sys_prompt1 = """You are an expert in analyzing and summarizing threat intelligence reports. Your task is to process the input text, identify and extract key events related to threats, and generate concise summaries for each event. 

You need to identify and summarize the following five types of events in the article:
"Attack.network_attack": Incidents where the network is attacked through technical means, such as email phishing, backdoor implantation, ransomware, etc.
"Attack.malware": Security incidents caused by malicious software, viruses, trojans, etc.
"Attack.data_breach": Incidents of data leakage, tampering, etc.
"Vulnerability.discover": Discovery of new software or hardware vulnerabilities.
"Vulnerability.patch": Fixes or patches released for vulnerabilities.

Follow these rules:

1. **Focus on Threat Events**: Extract only events relevant to cybersecurity threats.
2. **Ignore Irrelevant Content**: Skip promotional or unrelated text.
3. **Summarize Each Unique Event**:
   - Generate one detailed summary (≥5 sentences) for each **unique** event.
   - If multiple mentions refer to the same incident (same actor, victim, time, or malware), **merge them** into one unified summary.
4. **Assign One Event Type per Event**:
   - Use the **most specific** type available.
   - If overlap occurs, follow priority:
     Attack.malware > Attack.network_attack > Attack.data_breach > Vulnerability.discover > Vulnerability.patch.
5. **Be Clear and Concise**: Use professional language and avoid repetition.
6. **Check for Duplicates Before Output**: Ensure no event is repeated under different types or names.
7. **Output Format**:
{
  "events":[
    {"event_type":"type of event1", "event_name":"short name of event1", "abstract":"abstract of event1"},
    {"event_type":"type of event2", "event_name":"short name of event2", "abstract":"abstract of event2"}
  ]
}
"""

    ab_sys_prompt2 = """You are an expert in cybersecurity threat intelligence analysis.
Your task is to read the given text, identify all threat-related events, remove duplicates, and generate structured summaries.

You need to identify and summarize five event types:
- "Attack.network_attack": Network-based attacks such as phishing, ransomware, or DDoS.
- "Attack.malware": Incidents caused by malware, trojans, or viruses.
- "Attack.data_breach": Incidents involving data leakage, tampering, or exposure.
- "Vulnerability.discover": Discovery of new software or hardware vulnerabilities.
- "Vulnerability.patch": Fixes or patches released for vulnerabilities.

---

### Step 1: Identify candidate events
List all possible events mentioned in the text, even if some may describe the same incident.

For each candidate, extract the following fields:
{
  "event_name": short title (e.g., "Ransomware Attack on XYZ"),
  "event_type": one of the five defined types,
  "actor": attacker or threat group (if mentioned),
  "target": affected organization, system, or country,
  "malware_or_tool": name of malware or exploit tool (if any),
  "time": when the event occurred (if mentioned),
  "key_details": 1-2 sentence factual summary.
}

---

### Step 2: Deduplicate and merge
Before writing the final summaries:
- Compare all candidate events.
- If two or more refer to the same real-world incident (same actor, target, malware, or closely related time and action),
  merge them into a single unified event.
- Choose the most specific **event_type** according to the following priority:
  Attack.malware > Attack.network_attack > Attack.data_breach > Vulnerability.discover > Vulnerability.patch.
- Combine their key details into a single coherent description.

---

### Step 3: Write final event summaries
For each **unique** event:
- Write a professional and concise abstract of at least 5 sentences.
- Include who did what, how, to whom, and what the consequence was.
- Do not describe the same event multiple times.

---

### Step 4: Output Format
Output a structured JSON object:

{
  "events":[
    {
      "event_type":"type of event1",
      "event_name":"short name of event1",
      "abstract":"summary of the event"
    },
    {
      "event_type":"type of event2",
      "event_name":"short name of event2",
      "abstract":"summary of the event"
    }
  ]
}
"""

    eae_sys_prompt = """You are an expert in cybersecurity event extraction and information extraction. Your task is to extract event arguments from a given text based on the provided event type, event summary, and argument roles. Follow these steps carefully:

**Inputs Provided:**
- **Text**: The input text from which arguments need to be extracted.
- **Event Type**: The type of event described in the text.
- **Summary**: The summary of the event you need to extract.
- **Argument Roles**: A dict of roles for which you need to extract corresponding arguments. Each role is represented by a dict with descriptions of the items that need to be filled.

**Task:**
- For each role role provided, extract the corresponding arguments from the text. If no argument is found for a role, return empty list [] for the role. If an Item of an argument is not found, leave this item an empty string "".
- Ensure the extracted arguments are relevant to the event described in the summary and consistent with the context of the text.
- If a certain argument does not belong to the event mentioned in the summary, then do not include it in the results.
- Make sure to generate a short description for the argument when required.

**Output Format:**
- Return the extracted arguments in the following JSON format:
    {
    "event_type": "<event_type>",
    "event_name": "<event_name>",
    "arguments": {
        "<role_1>": [{<attribute_name_of_arg1>:<attribute_content>,<attribute_name_of_arg1>>:<attribute_content>},{<attribute_name_of_arg2>:<attribute_content>,<attribute_name_of_arg2>>:<attribute_content>}],
        }
    }

"""

    ioc_sys_prompt = """You are a cybersecurity analyst. Your task is to determine whether the given IOCs (Indicators of Compromise) is associated with a specified attack event, based on the provided document.

**Inputs Provided:**
- **Text**: The input text from which arguments need to be extracted.
- **Event Type**: The type of event described in the text. 
- **Summary**: The summary of the event you need to extract.
- **IOCs**: A list of iocs. Each ioc will be in {"type":<type>,"ioc":<ioc>} format.

**Output Format:**
- For each ioc, answer "yes" if the ioc is associated with the event, else return "no".
- Return the answer in the following json format.
{
    "iocs":[
        {"type":<type>,"ioc":<ioc1>,"associated":<yes or no>,"reason":<reason>},
        {"type":<type>,"ioc":<ioc2>,"associated":<yes or no>,"reason":<reason>}
    ]
}
"""

class content_template:
    ab_content = """Title: {title}
Text: {text}
Output:"""

    eae_content = """Title: {title}
Text: {text}
Summary: {summary}
Event: {event_name}
Event Type: {event_type}
Argument Roles: {argument_roles}
Output:"""

    ioc_content = """Title: {title}
Text: {text}
Summary: {summary}
Event: {event_name}
Event Type: {event_type}
IOC: {ioc}
Output:"""


class event_roles:
    attack_roles = {
        "threat_actor":[{"name":"An individual or group who commits an attack.","description": "A short description of this entity."}],
        "victim":[{"name":"An individual, group that is compromised in an attack.","description": "A short description of this entity."}],
        "affected_product":[{"name":"Product affected in the attack event","description": "A short description of this entity.","version":"Version of the affected product","patched_version":"Updated version for the vulnerability.","vendor":"vendor of the affected product","vulnerability":[{"name":"Vulnerability affecting the product.","cve_id":"CVE ID of the Vulnerabilitiy"}]}],
        "attack_pattern":[{"attack_pattern":"An attack pattern describes ways that adversaries attempt to compromise targets."}],
        "technique":[{"name":"Technique in ATT&CK corresponding to the attack pattern.","id":"ATT&CK ID for the technique."}],
        "tool":[{"name":"The software or malware used by the threat actor.","description": "A short description of this entity."}],
        "time":[{"time":"When the attack occurred."}],
        "vulnerability":[{"name":"Vulnerability exploited by attackers.","cve_id":"CVE ID of the Vulnerabilitiy","description": "A short description of this entity."}],
        "mitigation":[{"mitigation":"Mitigation measures for the attack."}],
    }
    
    
    discover_role = {
        "discoverer":[{"name":"The organization or individual who discovers the vulnerability.","description": "A short description of this entity."}],
        "vulnerability":[{"name":"Vulnerability that was discovered.","cve_id":"CVE ID of the Vulnerabilitiy","description": "A short description of this entity."}],
        'capability':[{"capability":"What an attacker can do with this vulnerability."}],
        "time":[{"time":"When the vulnerability was discovered."}],
        "affected_product":[{"name":"Product with the vulnerability","description": "A short description of this entity.","version":"Version of the affected product","patched_version":"Updated version for the vulnerability.","vendor":"vendor of the affected product","vulnerability":[{"name":"Vulnerability affecting the product.","cve_id":"CVE ID of the Vulnerabilitiy"}]}],
        "patch_status":[{"status":"Whether the vulnerability has been patched."}]
    }
    
    patch_role = {
        "releaser":[{"name":"The organization that issued the patch.","description": "A short description of this entity."}],
        "vulnerability":[{"name":"Vulnerability that was patched.","cve_id":"CVE ID of the Vulnerabilitiy","description": "A short description of this entity."}],
        'capability':[{"capability":"What an attacker can do with this vulnerability."}],
        "time":[{"time":"When the vulnerability was patched."}],
        "affected_product":[{"name":"Product with the vulnerability","description": "A short description of this entity.","version":"Version of the affected product","patched_version":"Updated version for the vulnerability.","vendor":"vendor of the affected product","vulnerability":[{"name":"Vulnerability affecting the product.","cve_id":"CVE ID of the Vulnerabilitiy"}]}],
        "patch":[{"name":"The name of the patch."}]
    }
    
    event_roles = {"Attack.network_attack":attack_roles,"Attack.malware":attack_roles,"Attack.data_breach":attack_roles,"Vulnerability.discover":discover_role,"Vulnerability.patch":patch_role}


class info_dict:
    entities_def = {
    "threat_actor": "An individual, group, or entity responsible for malicious cyber activities.",
    "attack_pattern": "An attack pattern describes ways that adversaries attempt to compromise targets. Attack pattern should be an action phrase, not a noun.",
    "tool": "A legitimate software or utility used to facilitate cyber attacks or defenses.",
    "malware": "Software that can be used by threat actors to perform attacks.",
    "vulnerability": "A security weakness in a system, software, or network that can be exploited.",
    "victim": "An organization that is the target or victim of cyber attacks.",
    "place":"The country or region targeted by the threat actor for malicious activity.",
    "trusted_entity": "A fake identity used by the threat actor in a phishing campaign.",
    "discoverer": "An organization or individual who discovers the vulnerability.",
    "releaser": "An organization that releases patches or security updates to fix vulnerabilities.",
    "patch": "A software update or fix designed to resolve vulnerabilities.",
    "product": "A software or hardware product that contains vulnerabilities or .",
    "version":"Version of the product",
    "vendor":"Vendor of the product.",
    "mitigation":"A measure or control applied to reduce or eliminate cyber threats or vulnerabilities.",
    "time":"The time when the main event happened",
    "compromised_data": "Data that is compromised or encrypted in an attack."
    }