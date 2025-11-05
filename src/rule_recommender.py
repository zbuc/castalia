"""
Rule recommendation engine.

Analyzes triage history to identify patterns and suggest new automated rules.
"""

import sqlite3
from collections import defaultdict, Counter
from typing import List, Dict, Any, Tuple
import json
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RuleRecommender:
    """
    Analyzes triage decisions to recommend new automated rules.

    Patterns to detect:
    1. Same CVE always gets same decision → CVE-based rule
    2. Same package+CVE combination → Package-specific rule
    3. Same resource type + vulnerability type → Environment rule
    4. Same severity + resource type → Severity-based rule
    """

    def __init__(self, db_path='output/triage.db', min_confidence=0.85, min_samples=5):
        self.db_path = db_path
        self.min_confidence = min_confidence  # 85% agreement required
        self.min_samples = min_samples  # Need at least 5 examples

    def analyze_patterns(self) -> List[Dict[str, Any]]:
        """
        Analyze triage history and return recommended rules.

        Returns:
            List of rule recommendations with patterns and confidence scores
        """
        logger.info("Analyzing triage patterns...")

        recommendations = []

        # Pattern 1: CVE-based rules
        recommendations.extend(self._analyze_cve_patterns())

        # Pattern 2: Package+CVE rules
        recommendations.extend(self._analyze_package_cve_patterns())

        # Pattern 3: Environment-based rules
        recommendations.extend(self._analyze_environment_patterns())

        # Pattern 4: Severity-based rules
        recommendations.extend(self._analyze_severity_patterns())

        # Sort by confidence and sample size
        recommendations.sort(
            key=lambda x: (x['confidence'], x['sample_size']),
            reverse=True
        )

        logger.info(f"Found {len(recommendations)} rule recommendations")
        return recommendations

    def _analyze_cve_patterns(self) -> List[Dict]:
        """Find CVEs that consistently get the same decision."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''
            SELECT
                f.cve_id,
                td.decision,
                COUNT(*) as count,
                GROUP_CONCAT(td.rationale, ' | ') as rationales
            FROM triage_decisions td
            JOIN findings f ON td.finding_id = f.id
            WHERE f.cve_id IS NOT NULL AND f.cve_id != ''
            GROUP BY f.cve_id, td.decision
        ''')

        # Group by CVE and find dominant decision
        cve_decisions = defaultdict(list)
        for row in c.fetchall():
            cve_decisions[row['cve_id']].append({
                'decision': row['decision'],
                'count': row['count'],
                'rationales': row['rationales']
            })

        conn.close()

        recommendations = []
        for cve_id, decisions in cve_decisions.items():
            total_count = sum(d['count'] for d in decisions)

            if total_count < self.min_samples:
                continue

            # Find dominant decision
            dominant = max(decisions, key=lambda x: x['count'])
            confidence = dominant['count'] / total_count

            if confidence >= self.min_confidence:
                recommendations.append({
                    'type': 'cve_rule',
                    'pattern': f"CVE {cve_id}",
                    'condition': {'cve_id': cve_id},
                    'decision': dominant['decision'],
                    'confidence': confidence,
                    'sample_size': total_count,
                    'rationale': self._extract_common_rationale(dominant['rationales']),
                    'rule_code': self._generate_cve_rule_code(cve_id, dominant['decision'])
                })

        return recommendations

    def _analyze_package_cve_patterns(self) -> List[Dict]:
        """Find package+CVE combinations that consistently get the same decision."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''
            SELECT
                f.package_name,
                f.cve_id,
                td.decision,
                COUNT(*) as count,
                GROUP_CONCAT(td.rationale, ' | ') as rationales
            FROM triage_decisions td
            JOIN findings f ON td.finding_id = f.id
            WHERE f.package_name IS NOT NULL AND f.cve_id IS NOT NULL
            GROUP BY f.package_name, f.cve_id, td.decision
        ''')

        package_cve_decisions = defaultdict(list)
        for row in c.fetchall():
            key = (row['package_name'], row['cve_id'])
            package_cve_decisions[key].append({
                'decision': row['decision'],
                'count': row['count'],
                'rationales': row['rationales']
            })

        conn.close()

        recommendations = []
        for (package, cve), decisions in package_cve_decisions.items():
            total_count = sum(d['count'] for d in decisions)

            if total_count < self.min_samples:
                continue

            dominant = max(decisions, key=lambda x: x['count'])
            confidence = dominant['count'] / total_count

            if confidence >= self.min_confidence:
                recommendations.append({
                    'type': 'package_cve_rule',
                    'pattern': f"{package} with {cve}",
                    'condition': {'package_name': package, 'cve_id': cve},
                    'decision': dominant['decision'],
                    'confidence': confidence,
                    'sample_size': total_count,
                    'rationale': self._extract_common_rationale(dominant['rationales']),
                    'rule_code': self._generate_package_cve_rule_code(package, cve, dominant['decision'])
                })

        return recommendations

    def _analyze_environment_patterns(self) -> List[Dict]:
        """Find resource type + vulnerability type patterns."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''
            SELECT
                f.resource_type,
                f.vulnerability_type,
                td.decision,
                COUNT(*) as count,
                GROUP_CONCAT(td.rationale, ' | ') as rationales
            FROM triage_decisions td
            JOIN findings f ON td.finding_id = f.id
            WHERE f.resource_type IS NOT NULL AND f.vulnerability_type IS NOT NULL
            GROUP BY f.resource_type, f.vulnerability_type, td.decision
        ''')

        env_decisions = defaultdict(list)
        for row in c.fetchall():
            key = (row['resource_type'], row['vulnerability_type'])
            env_decisions[key].append({
                'decision': row['decision'],
                'count': row['count'],
                'rationales': row['rationales']
            })

        conn.close()

        recommendations = []
        for (resource_type, vuln_type), decisions in env_decisions.items():
            total_count = sum(d['count'] for d in decisions)

            if total_count < self.min_samples:
                continue

            dominant = max(decisions, key=lambda x: x['count'])
            confidence = dominant['count'] / total_count

            if confidence >= self.min_confidence:
                recommendations.append({
                    'type': 'environment_rule',
                    'pattern': f"{vuln_type} on {resource_type}",
                    'condition': {
                        'resource_type': resource_type,
                        'vulnerability_type': vuln_type
                    },
                    'decision': dominant['decision'],
                    'confidence': confidence,
                    'sample_size': total_count,
                    'rationale': self._extract_common_rationale(dominant['rationales']),
                    'rule_code': self._generate_environment_rule_code(
                        resource_type, vuln_type, dominant['decision']
                    )
                })

        return recommendations

    def _analyze_severity_patterns(self) -> List[Dict]:
        """Find severity + resource type patterns."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''
            SELECT
                f.severity,
                f.resource_type,
                td.decision,
                COUNT(*) as count,
                GROUP_CONCAT(td.rationale, ' | ') as rationales
            FROM triage_decisions td
            JOIN findings f ON td.finding_id = f.id
            GROUP BY f.severity, f.resource_type, td.decision
        ''')

        severity_decisions = defaultdict(list)
        for row in c.fetchall():
            key = (row['severity'], row['resource_type'])
            severity_decisions[key].append({
                'decision': row['decision'],
                'count': row['count'],
                'rationales': row['rationales']
            })

        conn.close()

        recommendations = []
        for (severity, resource_type), decisions in severity_decisions.items():
            total_count = sum(d['count'] for d in decisions)

            if total_count < self.min_samples:
                continue

            dominant = max(decisions, key=lambda x: x['count'])
            confidence = dominant['count'] / total_count

            # Only recommend if confidence is very high for severity rules
            if confidence >= 0.95:  # Higher threshold for severity
                recommendations.append({
                    'type': 'severity_rule',
                    'pattern': f"{severity} severity on {resource_type}",
                    'condition': {
                        'severity': severity,
                        'resource_type': resource_type
                    },
                    'decision': dominant['decision'],
                    'confidence': confidence,
                    'sample_size': total_count,
                    'rationale': self._extract_common_rationale(dominant['rationales']),
                    'rule_code': self._generate_severity_rule_code(
                        severity, resource_type, dominant['decision']
                    )
                })

        return recommendations

    def _extract_common_rationale(self, rationales_str: str) -> str:
        """Extract most common rationale from concatenated string."""
        rationales = rationales_str.split(' | ')

        # Find most common rationale
        counter = Counter(rationales)
        most_common = counter.most_common(1)[0][0]

        return most_common

    def _generate_cve_rule_code(self, cve_id: str, decision: str) -> str:
        """Generate Python code for CVE-based rule."""
        return f'''
# Auto-generated rule from triage patterns
if finding.get("cve_id") == "{cve_id}":
    return ("{decision}", 0.95, "Pattern learned from {self.min_samples}+ consistent triage decisions")
'''

    def _generate_package_cve_rule_code(self, package: str, cve: str, decision: str) -> str:
        """Generate Python code for package+CVE rule."""
        return f'''
# Auto-generated rule from triage patterns
if (finding.get("package_name") == "{package}" and
    finding.get("cve_id") == "{cve}"):
    return ("{decision}", 0.95, "{package} {cve} pattern from triage history")
'''

    def _generate_environment_rule_code(self, resource_type: str, vuln_type: str, decision: str) -> str:
        """Generate Python code for environment-based rule."""
        return f'''
# Auto-generated rule from triage patterns
if (finding.get("resource_type") == "{resource_type}" and
    "{vuln_type.lower()}" in finding.get("vulnerability_type", "").lower()):
    return ("{decision}", 0.90, "{vuln_type} on {resource_type} - learned pattern")
'''

    def _generate_severity_rule_code(self, severity: str, resource_type: str, decision: str) -> str:
        """Generate Python code for severity-based rule."""
        return f'''
# Auto-generated rule from triage patterns
if (finding.get("severity") == "{severity}" and
    finding.get("resource_type") == "{resource_type}"):
    return ("{decision}", 0.85, "{severity} findings on {resource_type} - learned pattern")
'''

    def save_recommendation(self, recommendation: Dict, approved: bool = False):
        """
        Save or approve a rule recommendation.

        Args:
            recommendation: Rule recommendation dict
            approved: Whether the rule has been approved for use
        """
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()

        # Create table if it doesn't exist
        c.execute('''
            CREATE TABLE IF NOT EXISTS rule_recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                pattern TEXT,
                condition TEXT,
                decision TEXT,
                confidence REAL,
                sample_size INTEGER,
                rationale TEXT,
                rule_code TEXT,
                approved INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        c.execute('''
            INSERT INTO rule_recommendations
            (type, pattern, condition, decision, confidence, sample_size, rationale, rule_code, approved)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            recommendation['type'],
            recommendation['pattern'],
            json.dumps(recommendation['condition']),
            recommendation['decision'],
            recommendation['confidence'],
            recommendation['sample_size'],
            recommendation['rationale'],
            recommendation['rule_code'],
            1 if approved else 0
        ))

        conn.commit()
        conn.close()

    def get_approved_rules(self) -> List[Dict]:
        """Get all approved rule recommendations for code generation."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''
            SELECT * FROM rule_recommendations
            WHERE approved = 1
            ORDER BY confidence DESC, sample_size DESC
        ''')

        rules = [dict(row) for row in c.fetchall()]
        conn.close()

        return rules


def main():
    """CLI for rule recommendation."""
    import argparse

    parser = argparse.ArgumentParser(description='Analyze triage patterns and recommend rules')
    parser.add_argument('--analyze', action='store_true', help='Analyze patterns')
    parser.add_argument('--min-confidence', type=float, default=0.85, help='Minimum confidence')
    parser.add_argument('--min-samples', type=int, default=5, help='Minimum samples')
    parser.add_argument('--save', action='store_true', help='Save recommendations')

    args = parser.parse_args()

    recommender = RuleRecommender(
        min_confidence=args.min_confidence,
        min_samples=args.min_samples
    )

    recommendations = recommender.analyze_patterns()

    print(f"\n=== Found {len(recommendations)} Rule Recommendations ===\n")

    for i, rec in enumerate(recommendations, 1):
        print(f"{i}. {rec['pattern']}")
        print(f"   Decision: {rec['decision']}")
        print(f"   Confidence: {rec['confidence']:.1%} ({rec['sample_size']} samples)")
        print(f"   Rationale: {rec['rationale']}")
        print(f"   Rule code:{rec['rule_code']}")
        print()

        if args.save:
            recommender.save_recommendation(rec, approved=False)

    if args.save:
        print(f"\nSaved {len(recommendations)} recommendations to database")
        print("Review and approve them in the web UI")


if __name__ == '__main__':
    main()
