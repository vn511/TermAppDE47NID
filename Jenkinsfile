// Jenkinsfile for TermAppDE47NID CI/CD Pipeline

pipeline {
    agent any
    
    options {
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 1, unit: 'HOURS')
        timestamps()
    }
    
    environment {
        JAVA_HOME = 'C:\\Program Files\\Java\\jdk-11.0.1'
        PYTHON_VERSION = '3.9'
        PROJECT_NAME = 'TermAppDE47NID'
        BUILD_OUTPUT = "${WORKSPACE}\\build"
    }
    
    parameters {
        choice(
            name: 'BUILD_PROFILE',
            choices: ['build', 'test', 'deploy'],
            description: 'Select build profile'
        )
    }
    
    stages {
        stage('Preparation') {
            steps {
                script {
                    echo "========== CI Pipeline Starting =========="
                    echo "Job: ${JOB_NAME}"
                    echo "Build Number: ${BUILD_NUMBER}"
                    echo "Build Profile: ${BUILD_PROFILE}"
                }
                
                checkout scm
                
                script {
                    // Get commit info
                    withEnv(['GIT_COMMIT_SHORT=`git rev-parse --short HEAD`']) {
                        env.GIT_SHORT = sh(returnStdout: true, script: 'git rev-parse --short HEAD').trim()
                    }
                }
            }
        }
        
        stage('Setup') {
            steps {
                script {
                    echo "Setting up build environment..."
                }
                
                // Setup Python
                sh '''
                    python --version
                    python -m pip install --upgrade pip
                    pip install pytest coverage pylint
                '''
                
                // Setup Java
                sh '''
                    java -version
                    javac -version
                '''
            }
        }
        
        // ========== BUILD STAGE ==========
        stage('Build') {
            steps {
                script {
                    echo "========== BUILD STAGE =========="
                }
                
                sh '''
                    echo "Compiling Java sources..."
                    python build.py build
                '''
                
                // Verify build output
                sh '''
                    if [ -f "${BUILD_OUTPUT}/TermAppDE47NID.jar" ]; then
                        echo "✓ JAR file created successfully"
                        ls -lah ${BUILD_OUTPUT}/*.jar
                    else
                        echo "ERROR: JAR file not found"
                        exit 1
                    fi
                '''
            }
        }
        
        // ========== TEST STAGE ==========
        stage('Test') {
            parallel {
                stage('Java Unit Tests') {
                    steps {
                        script {
                            echo "========== RUNNING JAVA UNIT TESTS =========="
                        }
                        
                        sh '''
                            python build.py test || true
                        '''
                        
                        junit testResults: 'build/test-results/**/*.xml', 
                              allowEmptyResults: true
                    }
                }
                
                stage('Python Unit Tests') {
                    steps {
                        script {
                            echo "========== RUNNING PYTHON UNIT TESTS =========="
                        }
                        
                        sh '''
                            pytest python/ --cov=python/lib --cov-report=xml --cov-report=html -v --junit-xml=junit-report.xml || true
                        '''
                        
                        publishHTML([
                            reportDir: 'htmlcov',
                            reportFiles: 'index.html',
                            reportName: 'Python Coverage Report'
                        ])
                    }
                }
            }
        }
        
        // ========== QUALITY CHECK STAGE ==========
        stage('Quality Analysis') {
            parallel {
                stage('Static Code Analysis') {
                    steps {
                        script {
                            echo "========== RUNNING CODE QUALITY CHECKS =========="
                        }
                        
                        sh '''
                            echo "Running Pylint analysis on Python code..."
                            pylint python/lib --exit-zero --output-format=parseable > pylint-report.txt || true
                        '''
                        
                        warnings(
                            consoleParsers: [[parserName: 'PyLint']],
                            failedTotalAll: '100',
                            unstableTotalAll: '50'
                        )
                    }
                }
                
                stage('Code Coverage') {
                    steps {
                        sh '''
                            if [ -f "coverage.xml" ]; then
                                echo "Coverage report generated"
                            fi
                        '''
                        
                        publishHTML([
                            reportDir: 'coverage-report',
                            reportFiles: 'index.html',
                            reportName: 'Code Coverage Report',
                            allowMissing: true
                        ])
                    }
                }
                
                stage('SonarQube Analysis') {
                    when {
                        environment name: 'SONAR_ENABLED', value: 'true'
                    }
                    steps {
                        script {
                            echo "SonarQube analysis skipped (configure via environment)"
                        }
                    }
                }
            }
        }
        
        // ========== ARTIFACT STAGE ==========
        stage('Artifact') {
            steps {
                script {
                    echo "========== ARTIFACT STAGE =========="
                }
                
                // Archive artifacts
                sh '''
                    if [ -d "${BUILD_OUTPUT}" ]; then
                        echo "Packaging artifacts..."
                        ls -la ${BUILD_OUTPUT}/
                    fi
                '''
                
                archiveArtifacts artifacts: 'build/**/*.jar', 
                                 allowEmptyArchive: false
            }
        }
    }
    
    post {
        always {
            script {
                echo "========== BUILD COMPLETED =========="
                currentBuild.description = "Commit: ${env.GIT_SHORT}"
            }
            
            // Publish test results
            junit testResults: '**/junit-report.xml', 
                  allowEmptyResults: true
            
            // Generate build summary
            sh '''
                echo "=== Build Summary ===" > build-summary.txt
                echo "Project: ${PROJECT_NAME}" >> build-summary.txt
                echo "Build Number: ${BUILD_NUMBER}" >> build-summary.txt
                echo "Status: ${currentBuild.result}" >> build-summary.txt
                echo "Duration: ${currentBuild.durationString}" >> build-summary.txt
                cat build-summary.txt
            '''
        }
        
        success {
            echo "✓ Build successful!"
            mail to: '${DEFAULT_RECIPIENTS}',
                 subject: "Build successful: ${JOB_NAME} #${BUILD_NUMBER}",
                 body: "Build completed successfully. Artifacts available in Jenkins."
        }
        
        failure {
            echo "✗ Build failed!"
            mail to: '${DEFAULT_RECIPIENTS}',
                 subject: "Build failed: ${JOB_NAME} #${BUILD_NUMBER}",
                 body: "Build failed. Check Jenkins console for details."
        }
        
        cleanup {
            cleanWs()
        }
    }
}
