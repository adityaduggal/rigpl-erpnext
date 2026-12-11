// Same rules as frappe/frappe commitlint.config.js. The types are in standards/GIT-STANDARDS.md.
module.exports = {
    rules: {
        "subject-empty": [2, "never"],
        "type-case": [2, "always", "lower-case"],
        "type-empty": [2, "never"],
        "type-enum": [
            2,
            "always",
            [
                "build",
                "chore",
                "ci",
                "docs",
                "feat",
                "fix",
                "perf",
                "refactor",
                "revert",
                "style",
                "test",
            ],
        ],
    },
};
