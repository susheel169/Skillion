from app.models.profile import StudentProfile
from app.models.session import AuthRateLimit, LoginSession
from app.models.user import User, UserRole

__all__ = ["AuthRateLimit", "LoginSession", "StudentProfile", "User", "UserRole"]

# Import the assessment tables so Alembic sees both phases.
from app.assessment import models as assessment_models

from app.recruitment import models as recruitment_models

from app.intelligence import models as intelligence_models

from app.institution import models as institution_models
