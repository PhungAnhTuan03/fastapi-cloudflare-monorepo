INSERT INTO auth_users (
	public_id, full_name, email, password_hash, role, status, created_at, updated_at
) VALUES (
	'user_seed_admin',
	'Quan tri My Business',
	'admin@my-business.vn',
	'pbkdf2_sha256$100000$5x0IJ3TXsHCudJYg2at6Tg==$O5DUrDeWp9xuPAYnPjZM8wACE7jmMfBcYvSK1q2SJ+8=',
	'admin',
	'active',
	CURRENT_TIMESTAMP,
	CURRENT_TIMESTAMP
)
ON CONFLICT(email) DO UPDATE SET
	full_name = excluded.full_name,
	password_hash = excluded.password_hash,
	role = excluded.role,
	status = 'active',
	updated_at = CURRENT_TIMESTAMP;

INSERT INTO auth_users (
	public_id, full_name, email, password_hash, role, status, created_at, updated_at
) VALUES (
	'user_seed_instructor',
	'Giang vien My Business',
	'giangvien@my-business.vn',
	'pbkdf2_sha256$100000$6mtRgCYFaYPeaL2e8hN5wA==$3s9jTORypn8aATeUTP0+dz+rx/lhT3L4hnLJZxADyPM=',
	'instructor',
	'active',
	CURRENT_TIMESTAMP,
	CURRENT_TIMESTAMP
)
ON CONFLICT(email) DO UPDATE SET
	full_name = excluded.full_name,
	password_hash = excluded.password_hash,
	role = excluded.role,
	status = 'active',
	updated_at = CURRENT_TIMESTAMP;

INSERT INTO auth_users (
	public_id, full_name, email, password_hash, role, status, created_at, updated_at
) VALUES (
	'user_seed_student',
	'Hoc vien My Business',
	'hocvien@my-business.vn',
	'pbkdf2_sha256$100000$J5NBOAHobeeEJM7RIZ4XjA==$7HydbIF8HUUwML1JBFbV48CRJxrdvpSSUwLo4mM0IW0=',
	'student',
	'active',
	CURRENT_TIMESTAMP,
	CURRENT_TIMESTAMP
)
ON CONFLICT(email) DO UPDATE SET
	full_name = excluded.full_name,
	password_hash = excluded.password_hash,
	role = excluded.role,
	status = 'active',
	updated_at = CURRENT_TIMESTAMP;
