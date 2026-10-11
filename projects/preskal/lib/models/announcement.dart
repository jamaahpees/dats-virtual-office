class Announcement {
  final String id;
  final String title;
  final String content;
  final bool isActive;
  final int priority;
  final bool isPopup;
  final String? createdByUsername;
  final DateTime createdAt;
  final DateTime? updatedAt;

  Announcement({
    required this.id,
    required this.title,
    required this.content,
    required this.isActive,
    required this.priority,
    this.isPopup = false,
    this.createdByUsername,
    required this.createdAt,
    this.updatedAt,
  });

  factory Announcement.fromJson(Map<String, dynamic> json) {
    return Announcement(
      id: json['id'] as String,
      title: json['title'] as String,
      content: json['content'] as String,
      isActive: (json['is_active'] as bool?) ?? false,
      priority: (json['priority'] as int?) ?? 0,
      isPopup: (json['is_popup'] as bool?) ?? false,
      createdByUsername: json['created_by_username'] as String?,
      createdAt: DateTime.parse(json['created_at'] as String),
      updatedAt: json['updated_at'] != null
          ? DateTime.parse(json['updated_at'] as String)
          : null,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'title': title,
      'content': content,
      'is_active': isActive,
      'priority': priority,
      'is_popup': isPopup,
      'created_by_username': createdByUsername,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt?.toIso8601String(),
    };
  }
}