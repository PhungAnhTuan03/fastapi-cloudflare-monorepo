UPDATE auth_users
SET password_hash = 'pbkdf2_sha256$100000$5x0IJ3TXsHCudJYg2at6Tg==$O5DUrDeWp9xuPAYnPjZM8wACE7jmMfBcYvSK1q2SJ+8=',
	status = 'active',
	updated_at = CURRENT_TIMESTAMP
WHERE email = 'admin@my-business.vn';

UPDATE auth_users
SET password_hash = 'pbkdf2_sha256$100000$6mtRgCYFaYPeaL2e8hN5wA==$3s9jTORypn8aATeUTP0+dz+rx/lhT3L4hnLJZxADyPM=',
	status = 'active',
	updated_at = CURRENT_TIMESTAMP
WHERE email = 'giangvien@my-business.vn';

UPDATE auth_users
SET password_hash = 'pbkdf2_sha256$100000$J5NBOAHobeeEJM7RIZ4XjA==$7HydbIF8HUUwML1JBFbV48CRJxrdvpSSUwLo4mM0IW0=',
	status = 'active',
	updated_at = CURRENT_TIMESTAMP
WHERE email = 'hocvien@my-business.vn';
