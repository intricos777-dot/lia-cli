#!/usr/bin/env python3
"""
Lia Legal Bridge - Connects Lia memory system with Law Library
Provides email scanning via himalaya and legal case compilation
"""

import asyncio
import json
import subprocess
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional

# Import law library
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "law-library"))
from src.database import init_db, search_case_law, search_federal_statutes
from src.api_clients import search_case_law as api_search_cases, search_us_code


class LiaLegalBridge:
    """Bridge between Lia memory system and Law Library"""
    
    LEGAL_TOPICS = {
        "constitutional": ["1st amendment", "4th amendment", "14th amendment", "due process", "equal protection", "free speech", "search and seizure", "civil rights"],
        "criminal": ["arrest", "conviction", "sentencing", "bail", "probation", "parole", "criminal defense", "miranda", "plea"],
        "civil": ["lawsuit", "plaintiff", "defendant", "damages", "injunction", "settlement", "negligence", "tort", "contract dispute"],
        "family": ["divorce", "custody", "child support", "alimony", "adoption", "domestic", "restraining order", "marriage"],
        "employment": ["discrimination", "harassment", "wrongful termination", "wage theft", "workers comp", "osha", "labor board"],
        "property": ["eviction", "landlord", "tenant", "foreclosure", "easement", "zoning", "real estate", "property damage"],
        "business": ["llc", "corporation", "contract", "intellectual property", "patent", "trademark", "securities", "fraud"],
        "immigration": ["visa", "green card", "deportation", "asylum", "uscis", "immigration court", "naturalization"]
    }
    
    def __init__(self):
        self.memory_file = Path.home() / ".lia-cli" / "data" / "memory" / "lia-memory.vault.json"
        init_db()
    
    def scan_emails(self, max_emails: int = 50) -> List[Dict[str, Any]]:
        """Scan emails via himalaya for legal content"""
        print("[*] Scanning emails via himalaya...")
        legal_emails = []
        
        try:
            # List envelopes
            result = subprocess.run(
                ["himalaya", "envelope", "list", "-w", str(max_emails)],
                capture_output=True, text=True, timeout=30
            )
            
            if result.returncode != 0:
                print(f"[!] Himalaya error: {result.stderr[:200]}")
                return []
            
            # Parse email IDs
            email_ids = []
            for line in result.stdout.strip().split("\n"):
                if line.strip():
                    parts = line.split()
                    if parts:
                        email_ids.append(parts[0])
            
            # Read each email and check for legal content
            for eid in email_ids[:max_emails]:
                try:
                    msg_result = subprocess.run(
                        ["himalaya", "message", "read", eid],
                        capture_output=True, text=True, timeout=10
                    )
                    
                    if msg_result.returncode == 0:
                        content = msg_result.stdout.lower()
                        subject = ""
                        
                        # Extract subject from headers
                        for line in msg_result.stdout.split("\n"):
                            if line.lower().startswith("subject:"):
                                subject = line[8:].strip()
                                break
                        
                        # Check for legal keywords
                        for topic, keywords in self.LEGAL_TOPICS.items():
                            for kw in keywords:
                                if kw in content or kw in subject.lower():
                                    legal_emails.append({
                                        "id": eid,
                                        "topic": topic,
                                        "keyword": kw,
                                        "subject": subject,
                                        "snippet": msg_result.stdout[:300]
                                    })
                                    break
                except subprocess.TimeoutExpired:
                    continue
                    
        except FileNotFoundError:
            print("[!] Himalaya not found")
        except Exception as e:
            print(f"[!] Email scan error: {e}")
        
        print(f"[*] Found {len(legal_emails)} emails with legal content")
        return legal_emails
    
    def scan_memory(self) -> List[Dict[str, Any]]:
        """Scan Lia memory vault for legal entries"""
        print("[*] Scanning Lia memory vault...")
        legal_memories = []
        
        if not self.memory_file.exists():
            print("[!] Memory vault not found")
            return []
        
        try:
            with open(self.memory_file) as f:
                vault = json.load(f)
            
            for entry in vault.get("entries", []):
                content = entry.get("content", "").lower()
                tags = [t.lower() for t in entry.get("tags", [])]
                
                for topic, keywords in self.LEGAL_TOPICS.items():
                    for kw in keywords:
                        if kw in content or any(kw in t for t in tags):
                            legal_memories.append({
                                "id": entry.get("id"),
                                "content": entry.get("content"),
                                "topic": topic,
                                "keyword": kw,
                                "timestamp": entry.get("timestamp")
                            })
                            break
        except Exception as e:
            print(f"[!] Memory scan error: {e}")
        
        print(f"[*] Found {len(legal_memories)} memory entries with legal content")
        return legal_memories
    
    def search_cases(self, queries: List[str], limit_per_query: int = 5) -> List[Dict[str, Any]]:
        """Search law library for cases"""
        print("[*] Searching law library...")
        all_cases = []
        
        for query in queries[:10]:
            try:
                # Local database
                local_cases = search_case_law(query)
                for case in local_cases[:limit_per_query]:
                    all_cases.append({
                        "source": "local_db",
                        "query": query,
                        "case": case
                    })
                
                # CourtListener API
                api_cases = api_search_cases(query)
                for case in api_cases[:limit_per_query]:
                    all_cases.append({
                        "source": "courtlistener",
                        "query": query,
                        "case": case
                    })
            except Exception as e:
                print(f"[!] Search error for '{query}': {e}")
        
        print(f"[*] Found {len(all_cases)} cases")
        return all_cases
    
    def compile_report(self, emails: List[Dict], memories: List[Dict], cases: List[Dict]) -> Dict[str, Any]:
        """Compile all findings into structured report"""
        report = {
            "generated": datetime.now().isoformat(),
            "summary": {
                "emails_scanned": len(emails),
                "memories_found": len(memories),
                "cases_found": len(cases)
            },
            "by_topic": {}
        }
        
        # Initialize topics
        for topic in self.LEGAL_TOPICS:
            report["by_topic"][topic] = {
                "emails": [],
                "memories": [],
                "cases": []
            }
        
        # Organize by topic
        for email in emails:
            report["by_topic"][email["topic"]]["emails"].append(email)
        
        for mem in memories:
            report["by_topic"][mem["topic"]]["memories"].append(mem)
        
        for case in cases:
            query = case["query"].lower()
            for topic, keywords in self.LEGAL_TOPICS.items():
                if any(kw in query for kw in keywords):
                    report["by_topic"][topic]["cases"].append(case)
                    break
        
        # Remove empty topics
        report["by_topic"] = {k: v for k, v in report["by_topic"].items() 
                             if any([v["emails"], v["memories"], v["cases"]])}
        
        return report
    
    def search_and_compile(self, query: str) -> Dict[str, Any]:
        """Main entry point: search emails, memory, and law library for a query"""
        print(f"\n{'='*60}")
        print(f"LEGAL RESEARCH: {query}")
        print(f"{'='*60}\n")
        
        # Determine relevant topics
        relevant_topics = []
        query_lower = query.lower()
        for topic, keywords in self.LEGAL_TOPICS.items():
            if any(kw in query_lower for kw in keywords) or topic in query_lower:
                relevant_topics.append(topic)
        
        if not relevant_topics:
            relevant_topics = ["civil", "constitutional"]  # Default topics
        
        # Scan sources
        emails = self.scan_emails(max_emails=30)
        memories = self.scan_memory()
        
        # Filter by relevant topics
        emails = [e for e in emails if e["topic"] in relevant_topics]
        memories = [m for m in memories if m["topic"] in relevant_topics]
        
        # Build search queries
        queries = [query]
        for topic in relevant_topics:
            queries.extend(self.LEGAL_TOPICS[topic][:2])
        
        # Search law library
        cases = self.search_cases(list(set(queries)))
        
        # Compile report
        report = self.compile_report(emails, memories, cases)
        
        return report
    
    def display_report(self, report: Dict[str, Any]):
        """Display report to console"""
        print("\n" + "="*70)
        print("LEGAL CASE RESEARCH REPORT")
        print("="*70)
        print(f"Generated: {report['generated']}")
        print(f"Emails with legal content: {report['summary']['emails_scanned']}")
        print(f"Memory entries: {report['summary']['memories_found']}")
        print(f"Cases found: {report['summary']['cases_found']}")
        print("="*70)
        
        for topic, data in report["by_topic"].items():
            print(f"\n{'─'*50}")
            print(f"📌 {topic.upper()}")
            print(f"{'─'*50}")
            
            if data["emails"]:
                print(f"\n  📧 Emails ({len(data['emails'])}):")
                for e in data["emails"][:3]:
                    print(f"     • [{e['keyword']}] {e.get('subject', 'No subject')[:60]}")
            
            if data["memories"]:
                print(f"\n  🧠 Memories ({len(data['memories'])}):")
                for m in data["memories"][:3]:
                    print(f"     • [{m['keyword']}] {m['content'][:60]}...")
            
            if data["cases"]:
                print(f"\n  ⚖️  Cases ({len(data['cases'])}):")
                for c in data["cases"][:5]:
                    case_data = c.get("case", {})
                    name = case_data.get("caseName", case_data.get("name", "Unknown"))
                    cite = case_data.get("citation", case_data.get("cite", "N/A"))
                    print(f"     • {name} ({cite})")
        
        print("\n" + "="*70)
    
    def save_report(self, report: Dict[str, Any], output_dir: str = None) -> Path:
        """Save report to JSON file"""
        if output_dir is None:
            output_dir = Path(__file__).parent / "data"
        else:
            output_dir = Path(output_dir)
        
        output_dir.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = output_dir / f"legal_report_{timestamp}.json"
        
        with open(filepath, "w") as f:
            json.dump(report, f, indent=2, default=str)
        
        print(f"\n[*] Report saved to: {filepath}")
        return filepath


async def main():
    """Main entry point"""
    bridge = LiaLegalBridge()
    
    # Example: Search for employment discrimination
    query = "employment discrimination"
    report = bridge.search_and_compile(query)
    bridge.display_report(report)
    bridge.save_report(report)


if __name__ == "__main__":
    asyncio.run(main())
