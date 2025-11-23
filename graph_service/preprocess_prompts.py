class preprocess_prompts:
    system_prompt = f"""The user will provide you with a piece of text from a threat intelligence report. Your task is to determine if this report is suitable for information extraction based on the following criteria:

    Presence of Attackers: Does the text mention any attackers (e.g., APT groups, hacker organizations)?
    Attack Tools: Are specific tools (e.g., malware, exploit kits) mentioned?
    Vulnerabilities: Does the text reference specific vulnerabilities (e.g., CVE identifiers)?
    Attack Techniques: Are the methods or techniques of the attack described?
    Attack Activities: Is there information about specific incidents or campaigns?
    Respond with yes if the text includes at least one of these elements. Otherwise, respond with no. """

    content_template = """Title: {title}
    Text: {text}
    Output:"""
