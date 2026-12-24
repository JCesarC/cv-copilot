"""The group of the skills section where each technology goes (docs/adr/0017).

The maintainer only has to say it where this list is wrong or says nothing, with `category` in the
profile file.
"""

from collections.abc import Callable, Iterable

from copilot.domain import SkillCategory, Technology

_USUAL = {
    SkillCategory.LANGUAGES: (
        "Bash, C, C#, C++, Dart, Elixir, Go, Golang, Java, JavaScript, Kotlin, PHP, Python, Ruby, "
        "Rust, Scala, Shell, SQL, Swift, TypeScript"
    ),
    SkillCategory.BACKEND: (
        ".NET, ASP.NET, Celery, Django, Express, Express.js, FastAPI, Fastify, Flask, GitHub API, "
        "GraphQL, gRPC, JUnit, Kafka, Laravel, NestJS, Node, Node.js, Pydantic, pytest, RabbitMQ, "
        "REST, Ruby on Rails, Slack API, Spring, Spring Boot, SQLAlchemy, Stripe, TypeORM, "
        "Prisma, Zod"
    ),
    SkillCategory.FRONTEND: (
        "Angular, CSS, Cypress, HTML, Jest, jQuery, Material UI, MUI, Next.js, Nuxt, Playwright, "
        "React, React Native, React Testing Library, Redux, Sass, Svelte, Tailwind, Tailwind CSS, "
        "Vite, Vitest, Vue, Vue.js, Webpack"
    ),
    SkillCategory.DATABASES: (
        "DynamoDB, Elasticsearch, Firestore, MariaDB, MongoDB, MySQL, OpenSearch, pgvector, "
        "Postgres, PostgreSQL, Redis, SQL Server, SQLite, Supabase"
    ),
    SkillCategory.CLOUD_DEVOPS: (
        "Amazon API Gateway, Amazon CloudFront, Amazon EC2, Amazon ECS, Amazon EKS, Amazon RDS, "
        "Amazon S3, Amazon SNS, Amazon SQS, Amazon Web Services, Ansible, AWS, AWS CDK, "
        "AWS Lambda, Azure, CI/CD, CircleCI, CloudFormation, CloudWatch, Datadog, Docker, "
        "Firebase, Git, GitHub Actions, GitLab CI, GCP, Google Cloud, Grafana, Jenkins, "
        "Kubernetes, Linux, Nginx, OpenTelemetry, Prometheus, Serverless, Terraform, Vercel"
    ),
    SkillCategory.AI: (
        "Anthropic API, Claude, Claude API, Claude Code, Cursor, GitHub Copilot, GPT-4, "
        "Hugging Face, LangChain, LangGraph, LLM, MCP, OpenAI, OpenAI API, PyTorch, RAG, "
        "scikit-learn, TensorFlow"
    ),
}
_BY_NAME = {
    name.casefold(): category for category, names in _USUAL.items() for name in names.split(", ")
}


def category_lookup(
    technologies: Iterable[Technology] = (),
) -> Callable[[str], SkillCategory | None]:
    """The group of a skill by its name, or None if nobody gave it one.

    A skill can be spelled as the posting does, so any name or alias of a technology finds it. What
    the maintainer chose wins over the usual group.
    """
    chosen: dict[str, SkillCategory] = {}
    usual: dict[str, SkillCategory] = {}
    for technology in technologies:
        terms = [term.casefold() for term in (technology.name, *technology.aliases)]
        if technology.category:
            chosen.update(dict.fromkeys(terms, technology.category))
        elif found := next((_BY_NAME[term] for term in terms if term in _BY_NAME), None):
            usual.update(dict.fromkeys(terms, found))

    def category_of(name: str) -> SkillCategory | None:
        term = name.casefold()
        return chosen.get(term) or usual.get(term) or _BY_NAME.get(term)

    return category_of
