CREATE USER IF NOT EXISTS 'mariapersist'@'%' IDENTIFIED BY 'password';
GRANT ALL PRIVILEGES ON mariapersist.* TO 'mariapersist'@'%';
GRANT REPLICATION SLAVE ON *.* TO 'mariapersist'@'%';
GRANT PROCESS ON *.* TO 'mariapersist'@'%';
FLUSH PRIVILEGES;
