from enum import Enum
class ContentType(Enum):
    TEXT, PHOTO, VIDEO, GIF, YOUTUBE, *_ = [1, 2, 3, 4, 5, 6]
# +1: inferred: [Instance(name='GIF'), Instance(name='PHOTO'), Instance(name='TEXT'), Instance(name='VIDEO'), Instance(name='YOUTUBE')]
ContentType.TEXT
